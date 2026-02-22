"""Integration-style tests for FastAPI runtime behavior."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from src.infrastructure import api as api_module


async def _basic_stream(**_kwargs):
    yield 'data: {"chunk": "ok"}\n\n'
    yield 'data: {"done": true}\n\n'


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
