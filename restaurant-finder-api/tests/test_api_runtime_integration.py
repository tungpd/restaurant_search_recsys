"""Integration-style tests for FastAPI runtime behavior."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from src.infrastructure import api as api_module


async def _basic_stream(**_kwargs):
    yield 'data: {"chunk": "ok"}\n\n'
    yield 'data: {"done": true}\n\n'


class _FakeMemoryProvider:
    def __init__(self):
        self.last_limit: int | None = None

    def list_memories_for_ui(
        self,
        actor_id: str,
        session_id: str,
        limit_per_category: int,
        categories: list[str],
    ) -> dict:
        self.last_limit = limit_per_category
        _ = actor_id, categories
        return {
            "preferences": {"total": 0, "items": []},
            "facts": {
                "total": 2,
                "items": [
                    {
                        "id": 2,
                        "category": "facts",
                        "content": "same session fact",
                        "created_at": "2026-02-22 10:00:00",
                        "session_id": session_id,
                    },
                    {
                        "id": 1,
                        "category": "facts",
                        "content": "same user old session fact",
                        "created_at": "2026-02-21 09:00:00",
                        "session_id": "old-session",
                    },
                ],
            },
            "summaries": {"total": 1, "items": []},
        }


def test_health_endpoint_returns_ok():
    client = TestClient(api_module.app)
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_invoke_returns_sse_headers_and_stream(monkeypatch):
    monkeypatch.setattr(api_module, "stream_response", _basic_stream)

    client = TestClient(api_module.app)
    response = client.post("/invocations", json={"prompt": "hello"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache, no-transform"
    assert response.headers["x-accel-buffering"] == "no"
    assert 'data: {"chunk": "ok"}' in response.text
    assert 'data: {"done": true}' in response.text


def test_invoke_returns_500_when_stream_setup_fails(monkeypatch):
    def _raise(*_args, **_kwargs):
        raise RuntimeError("stream setup failed")

    monkeypatch.setattr(api_module, "stream_response", _raise)

    client = TestClient(api_module.app)
    response = client.post("/invocations", json={"prompt": "hello"})

    assert response.status_code == 500
    assert "stream setup failed" in response.json()["error"]


@pytest.mark.asyncio
async def test_sse_event_stream_emits_heartbeat_then_payload(monkeypatch):
    monkeypatch.setattr(api_module.settings, "API_STREAM_HEARTBEAT_SECONDS", 1)

    async def _slow_generator():
        await asyncio.sleep(1.1)
        yield 'data: {"chunk": "late"}\n\n'

    sse_gen = api_module._sse_event_stream(_slow_generator())

    first = await anext(sse_gen)

    assert first == ": keep-alive\n\n"

    await sse_gen.aclose()


def test_memory_endpoint_returns_expected_schema(monkeypatch):
    fake_memory = _FakeMemoryProvider()
    monkeypatch.setattr(api_module, "get_memory_provider", lambda: fake_memory)

    client = TestClient(api_module.app)
    response = client.get(
        "/memory",
        params={"customer_name": "Guest", "conversation_id": "conv-1"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["actor_id"] == "user:guest"
    assert payload["conversation_id"] == "conv-1"
    assert payload["limit_per_category"] == 10
    assert set(payload["totals"]) == {"preferences", "facts", "summaries"}
    assert set(payload["memories"]) == {"preferences", "facts", "summaries"}
    assert payload["memories"]["facts"][0]["source"] == "current_session"
    assert payload["memories"]["facts"][1]["source"] == "same_user"


def test_memory_endpoint_requires_conversation_id():
    client = TestClient(api_module.app)
    response = client.get("/memory", params={"customer_name": "Guest"})

    assert response.status_code == 422


def test_memory_endpoint_validates_limit_per_category():
    client = TestClient(api_module.app)
    response = client.get(
        "/memory",
        params={
            "customer_name": "Guest",
            "conversation_id": "conv-1",
            "limit_per_category": 51,
        },
    )

    assert response.status_code == 422


def test_memory_endpoint_enforces_response_limit(monkeypatch):
    fake_memory = _FakeMemoryProvider()
    monkeypatch.setattr(api_module, "get_memory_provider", lambda: fake_memory)

    client = TestClient(api_module.app)
    response = client.get(
        "/memory",
        params={
            "customer_name": "Guest",
            "conversation_id": "conv-1",
            "limit_per_category": 1,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert fake_memory.last_limit == 1
    assert len(payload["memories"]["facts"]) == 1
