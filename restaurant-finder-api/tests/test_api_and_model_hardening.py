"""Regression tests for API and model hardening changes."""

from collections.abc import AsyncGenerator

from fastapi.testclient import TestClient

from src.infrastructure import api as api_module
from src.infrastructure.model import ModelType, get_model


async def _fake_stream_response(**kwargs) -> AsyncGenerator[str, None]:
    _ = kwargs
    yield 'data: {"chunk": "ok"}\n\n'
    yield 'data: {"done": true}\n\n'


def test_invoke_rejects_whitespace_prompt(monkeypatch):
    monkeypatch.setattr(api_module, "stream_response", _fake_stream_response)

    client = TestClient(api_module.app)
    response = client.post(
        "/invocations",
        json={"prompt": "   ", "customer_name": "Guest", "conversation_id": "c1"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Missing prompt"


def test_invoke_enforces_prompt_max_length(monkeypatch):
    monkeypatch.setattr(api_module, "stream_response", _fake_stream_response)

    client = TestClient(api_module.app)
    response = client.post(
        "/invocations",
        json={
            "prompt": "x" * (api_module.settings.API_MAX_PROMPT_CHARS + 1),
            "customer_name": "Guest",
        },
    )

    assert response.status_code == 422


def test_get_model_uses_cached_instances(monkeypatch):
    monkeypatch.setattr("src.infrastructure.model.settings.GROQ_API_KEY", "test-key")
    monkeypatch.setattr("src.infrastructure.model.settings.GROQ_API_BASE_URL", "https://api.groq.com/openai/v1")

    model_a = get_model(temperature=0.0, model_type=ModelType.ROUTER)
    model_b = get_model(temperature=0.0, model_type=ModelType.ROUTER)
    model_c = get_model(temperature=0.3, model_type=ModelType.ROUTER)

    assert model_a is model_b
    assert model_a is not model_c
