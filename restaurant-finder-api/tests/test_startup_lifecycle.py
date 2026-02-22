"""Unit tests for startup/shutdown lifecycle behaviors."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from src.infrastructure import api as api_module
from src.infrastructure import startup as startup_module


@pytest.mark.asyncio
async def test_initialize_infrastructure_warmup_success(monkeypatch):
    monkeypatch.setattr(startup_module, "_startup_complete", False)

    init_obs = Mock(return_value=SimpleNamespace(enabled=True))
    guardrail_manager = SimpleNamespace(create_or_get_guardrail=lambda: {"id": "g1", "version": "v1"})
    get_model = Mock()
    warm_graph = AsyncMock()

    monkeypatch.setattr(startup_module, "initialize_observability", init_obs)
    monkeypatch.setattr(startup_module, "get_guardrail_manager", lambda: guardrail_manager)
    monkeypatch.setattr(startup_module, "get_memory_provider", lambda: object())
    monkeypatch.setattr(startup_module, "get_model", get_model)
    monkeypatch.setattr(startup_module, "create_orchestrator_graph", warm_graph)
    monkeypatch.setattr(startup_module.settings, "STARTUP_WARMUP_MODELS", True)
    monkeypatch.setattr(startup_module.settings, "STARTUP_WARMUP_GRAPH", True)

    result = await startup_module.initialize_infrastructure()

    assert result["observability"]["status"] == "success"
    assert result["guardrails"]["status"] == "success"
    assert result["memory"]["status"] == "success"
    assert result["warmup"]["status"] == "success"
    assert get_model.call_count == 2
    warm_graph.assert_awaited_once()


@pytest.mark.asyncio
async def test_initialize_infrastructure_idempotent(monkeypatch):
    monkeypatch.setattr(startup_module, "_startup_complete", True)

    result = await startup_module.initialize_infrastructure()

    assert result == {"status": "already_initialized"}


@pytest.mark.asyncio
async def test_initialize_infrastructure_warmup_error_is_non_fatal(monkeypatch):
    monkeypatch.setattr(startup_module, "_startup_complete", False)

    monkeypatch.setattr(
        startup_module,
        "initialize_observability",
        lambda **_kwargs: SimpleNamespace(enabled=False),
    )
    monkeypatch.setattr(
        startup_module,
        "get_guardrail_manager",
        lambda: SimpleNamespace(create_or_get_guardrail=lambda: {"id": "g", "version": "v"}),
    )
    monkeypatch.setattr(startup_module, "get_memory_provider", lambda: object())
    monkeypatch.setattr(startup_module, "get_model", lambda **_kwargs: object())

    async def _raise_graph():
        raise RuntimeError("graph warmup failed")

    monkeypatch.setattr(startup_module, "create_orchestrator_graph", _raise_graph)
    monkeypatch.setattr(startup_module.settings, "STARTUP_WARMUP_MODELS", True)
    monkeypatch.setattr(startup_module.settings, "STARTUP_WARMUP_GRAPH", True)

    result = await startup_module.initialize_infrastructure()

    assert result["observability"]["status"] == "disabled"
    assert result["warmup"]["status"] == "error"
    assert "graph warmup failed" in result["warmup"]["errors"][0]


@pytest.mark.asyncio
async def test_shutdown_event_closes_resources(monkeypatch):
    memory_close = Mock()
    memory_provider = SimpleNamespace(close=memory_close)
    close_data_resources = AsyncMock()
    close_browser_resources = AsyncMock()
    add_span_event = Mock()

    monkeypatch.setattr(api_module, "get_memory_provider", lambda: memory_provider)
    monkeypatch.setattr(api_module, "close_restaurant_data_resources", close_data_resources)
    monkeypatch.setattr(api_module, "cleanup_browser_sessions", close_browser_resources)
    monkeypatch.setattr(
        api_module,
        "get_observability_manager",
        lambda: SimpleNamespace(add_span_event=add_span_event),
    )

    await api_module.shutdown_event()

    memory_close.assert_called_once()
    close_data_resources.assert_awaited_once()
    close_browser_resources.assert_awaited_once()
    add_span_event.assert_called_once_with("service.shutdown")
