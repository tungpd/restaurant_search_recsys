"""Unit tests for workflow edges and memory hooks."""

from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from src.application.orchestrator.workflow import edges as edges_module
from src.application.orchestrator.workflow import nodes as nodes_module


class _DummyObservability:
    def __init__(self):
        self.events: list[tuple[str, dict | None]] = []

    @contextmanager
    def create_span(self, *_args, **_kwargs):
        yield

    def add_span_event(self, name: str, attributes: dict | None = None) -> None:
        self.events.append((name, attributes))

    def record_workflow_step(self, **_kwargs) -> None:
        return None


def test_route_by_intent_routes_expected_paths():
    assert edges_module.route_by_intent({"intent": "restaurant_search"}) == "search_agent"
    assert edges_module.route_by_intent({"intent": "simple"}) == "simple_response"
    assert edges_module.route_by_intent({"intent": "off_topic"}) == "simple_response"


def test_should_continue_search_agent_returns_end_with_no_messages():
    state = {"messages": [], "tool_call_count": 0}
    assert edges_module.should_continue_search_agent(state) == "end"


def test_should_continue_search_agent_routes_to_tools_when_tool_calls_present(monkeypatch):
    monkeypatch.setattr(edges_module, "MAX_TOOL_CALLS_PER_TURN", 4)
    state = {
        "messages": [AIMessage(content="", tool_calls=[{"id": "tc-1", "name": "restaurant_data_tool", "args": {}}])],
        "tool_call_count": 1,
    }

    assert edges_module.should_continue_search_agent(state) == "tools"


def test_should_continue_search_agent_enforces_tool_limit(monkeypatch):
    monkeypatch.setattr(edges_module, "MAX_TOOL_CALLS_PER_TURN", 1)
    state = {
        "messages": [AIMessage(content="", tool_calls=[{"id": "tc-1", "name": "restaurant_data_tool", "args": {}}])],
        "tool_call_count": 1,
    }

    route = edges_module.should_continue_search_agent(state)

    assert route == "end"
    assert isinstance(state["messages"][-1], AIMessage)
    assert "tool limit" in state["messages"][-1].content


@pytest.mark.asyncio
async def test_memory_pre_hook_injects_capped_system_context(monkeypatch):
    obs = _DummyObservability()

    memory_provider = SimpleNamespace(
        retrieve_memories=Mock(
            return_value={
                "preferences": [{"content": "loves sushi " * 40}],
                "facts": [{"content": "prefers window seating " * 40}],
                "summaries": [{"content": "last chat discussed date night options " * 40}],
            }
        )
    )

    monkeypatch.setattr(nodes_module, "get_observability_manager", lambda: obs)
    monkeypatch.setattr(nodes_module, "get_memory_provider", lambda: memory_provider)
    monkeypatch.setattr(nodes_module.settings, "MEMORY_PRELOAD_TOP_K", 2)
    monkeypatch.setattr(nodes_module.settings, "MEMORY_PRELOAD_MAX_CHARS", 80)

    state = {"messages": [HumanMessage(content="Find me dinner")]} 
    config = {"configurable": {"actor_id": "user:alex", "thread_id": "session-1"}}

    result = await nodes_module.memory_pre_hook(state, config)

    assert "messages" in result
    assert isinstance(result["messages"][0], SystemMessage)
    assert result["messages"][0].content.startswith("[Memory Context:")
    assert "..." in result["messages"][0].content
    assert len(result["messages"][0].content) <= 230
    memory_provider.retrieve_memories.assert_called_once()


@pytest.mark.asyncio
async def test_memory_pre_hook_returns_empty_on_failure(monkeypatch):
    obs = _DummyObservability()
    memory_provider = SimpleNamespace(retrieve_memories=Mock(side_effect=RuntimeError("db down")))

    monkeypatch.setattr(nodes_module, "get_observability_manager", lambda: obs)
    monkeypatch.setattr(nodes_module, "get_memory_provider", lambda: memory_provider)

    result = await nodes_module.memory_pre_hook(
        {"messages": [HumanMessage(content="hello")]},
        {"configurable": {"actor_id": "u", "thread_id": "s"}},
    )

    assert result == {}


@pytest.mark.asyncio
async def test_memory_post_hook_persists_user_and_assistant_turn(monkeypatch):
    obs = _DummyObservability()
    process_turn = Mock(return_value={"success": True})

    monkeypatch.setattr(nodes_module, "get_observability_manager", lambda: obs)
    monkeypatch.setattr(nodes_module, "get_memory_provider", lambda: SimpleNamespace(process_turn=process_turn))

    state = {
        "messages": [
            HumanMessage(content="I want sushi"),
            AIMessage(content="Try these sushi places."),
        ]
    }
    config = {"configurable": {"actor_id": "user:alex", "thread_id": "session-1"}}

    result = await nodes_module.memory_post_hook(state, config)

    assert result == {}
    process_turn.assert_called_once_with(
        "user:alex",
        "session-1",
        "I want sushi",
        "Try these sushi places.",
    )


@pytest.mark.asyncio
async def test_memory_post_hook_skips_when_message_pair_missing(monkeypatch):
    obs = _DummyObservability()
    process_turn = Mock(return_value={"success": True})

    monkeypatch.setattr(nodes_module, "get_observability_manager", lambda: obs)
    monkeypatch.setattr(nodes_module, "get_memory_provider", lambda: SimpleNamespace(process_turn=process_turn))

    result = await nodes_module.memory_post_hook(
        {"messages": [HumanMessage(content="only user message")]},
        {"configurable": {"actor_id": "user:alex", "thread_id": "session-1"}},
    )

    assert result == {}
    process_turn.assert_not_called()
