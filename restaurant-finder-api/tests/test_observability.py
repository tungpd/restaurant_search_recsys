"""Unit tests for observability context handling."""

from __future__ import annotations

import contextvars

import pytest

from src.infrastructure.observability import OTEL_AVAILABLE, ObservabilityManager


@pytest.mark.skipif(not OTEL_AVAILABLE, reason="OpenTelemetry not installed")
def test_clear_session_context_handles_cross_context_token():
    """Detaching in a different context should not raise noisy traceback logs."""
    manager = ObservabilityManager(service_name="test-observability", enabled=True)
    token = manager.set_session_id("session-123")
    assert token is not None

    # Run cleanup from a fresh context to simulate async streaming teardown.
    contextvars.Context().run(lambda: manager.clear_session_context(token))

    # Clean up the original token in the original context.
    manager.clear_session_context(token)
