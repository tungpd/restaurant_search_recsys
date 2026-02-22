"""Unit tests for API-boundary streaming guardrail behavior."""

from __future__ import annotations

from contextlib import contextmanager
import json

import pytest

from src.infrastructure import streaming as streaming_module
from src.infrastructure.guardrails import GuardrailResult


class _DummyObservability:
    def __init__(self):
        self.events: list[tuple[str, dict | None]] = []

    @contextmanager
    def session_context(self, _session_id: str):
        yield

    @contextmanager
    def create_span(self, *_args, **_kwargs):
        yield

    def add_span_event(self, name: str, attributes: dict | None = None) -> None:
        self.events.append((name, attributes))


async def _collect(gen):
    return [chunk async for chunk in gen]


def _parse_sse_data(raw_chunk: str) -> dict:
    assert raw_chunk.startswith("data: ")
    return json.loads(raw_chunk[6:].strip())


@pytest.mark.asyncio
async def test_stream_response_blocks_disallowed_input(monkeypatch):
    obs = _DummyObservability()

    monkeypatch.setattr(streaming_module, "get_observability_manager", lambda: obs)
    monkeypatch.setattr(
        streaming_module,
        "apply_input_guardrail",
        lambda _text: GuardrailResult(allowed=False, action="block"),
    )

    async def _should_not_be_called(**_kwargs):
        raise AssertionError("orchestrator should not run when input is blocked")
        yield ""

    monkeypatch.setattr(streaming_module, "get_streaming_response", _should_not_be_called)

    chunks = await _collect(streaming_module.stream_response("bad input"))

    assert len(chunks) == 2
    assert _parse_sse_data(chunks[0])["blocked"] is True
    assert _parse_sse_data(chunks[1])["done"] is True
    assert any(name == "guardrail.blocked" for name, _ in obs.events)


@pytest.mark.asyncio
async def test_stream_response_blocks_unsafe_output_chunk(monkeypatch):
    obs = _DummyObservability()

    monkeypatch.setattr(streaming_module, "get_observability_manager", lambda: obs)
    monkeypatch.setattr(
        streaming_module,
        "apply_input_guardrail",
        lambda text: GuardrailResult(allowed=True, output=text),
    )

    def _output_guardrail(text: str) -> GuardrailResult:
        if text == "blocked":
            return GuardrailResult(allowed=False, action="block", output="")
        return GuardrailResult(allowed=True, output=text)

    monkeypatch.setattr(streaming_module, "apply_output_guardrail", _output_guardrail)

    async def _fake_orchestrator(**_kwargs):
        yield "ok"
        yield "blocked"
        yield "never"

    monkeypatch.setattr(streaming_module, "get_streaming_response", _fake_orchestrator)

    chunks = await _collect(streaming_module.stream_response("safe input"))
    parsed = [_parse_sse_data(c) for c in chunks]

    assert parsed[0] == {"chunk": "ok"}
    assert parsed[1]["blocked"] is True
    assert parsed[2]["done"] is True


@pytest.mark.asyncio
async def test_stream_response_streams_chunks_and_done(monkeypatch):
    obs = _DummyObservability()
    captured_messages: list[str] = []

    monkeypatch.setattr(streaming_module, "get_observability_manager", lambda: obs)
    monkeypatch.setattr(
        streaming_module,
        "apply_input_guardrail",
        lambda _text: GuardrailResult(allowed=True, action="modify", output="sanitized prompt"),
    )
    monkeypatch.setattr(
        streaming_module,
        "apply_output_guardrail",
        lambda text: GuardrailResult(allowed=True, output=text.replace("x", "y")),
    )

    async def _fake_orchestrator(**kwargs):
        captured_messages.append(kwargs["messages"])
        yield "x-1"
        yield "x-2"

    monkeypatch.setattr(streaming_module, "get_streaming_response", _fake_orchestrator)

    chunks = await _collect(
        streaming_module.stream_response(
            user_input="raw prompt",
            customer_name="Casey",
            conversation_id="conv-123",
        )
    )
    parsed = [_parse_sse_data(c) for c in chunks]

    assert captured_messages == ["sanitized prompt"]
    assert parsed == [
        {"chunk": "y-1"},
        {"chunk": "y-2"},
        {"done": True},
    ]
    assert any(name == "request.complete" for name, _ in obs.events)


@pytest.mark.asyncio
async def test_stream_response_yields_error_event_on_exception(monkeypatch):
    obs = _DummyObservability()

    monkeypatch.setattr(streaming_module, "get_observability_manager", lambda: obs)
    monkeypatch.setattr(
        streaming_module,
        "apply_input_guardrail",
        lambda text: GuardrailResult(allowed=True, output=text),
    )

    async def _raising_orchestrator(**_kwargs):
        raise ValueError("boom")
        yield ""

    monkeypatch.setattr(streaming_module, "get_streaming_response", _raising_orchestrator)

    chunks = await _collect(streaming_module.stream_response("hello"))

    assert len(chunks) == 1
    payload = _parse_sse_data(chunks[0])
    assert "error" in payload
    assert "ValueError: boom" in payload["error"]
    assert any(name == "request.error" for name, _ in obs.events)
