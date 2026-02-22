import asyncio

from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
from loguru import logger

from src.application.orchestrator.workflow.state import OrchestratorState
from src.application.orchestrator.workflow.nodes import (
    router_node,
    search_agent_node,
    simple_response_node,
    memory_post_hook,
    memory_pre_hook,
)
from src.application.orchestrator.workflow.edges import (
    route_by_intent,
    should_continue_search_agent,
)
from src.application.orchestrator.workflow.tools import get_orchestrator_tools
from src.infrastructure.memory import get_memory_provider


_graph_instance = None
_graph_lock: asyncio.Lock | None = None


async def create_orchestrator_graph(force_recreate: bool = False):
    """
    Create the workflow graph with Router + Search Agent (ReAct pattern).

    Uses a module-level singleton pattern instead of @lru_cache to support
    dynamic tool loading based on configuration changes.

    Note: Guardrails are applied at the API layer (utils.py), not in the graph.
    This keeps the graph focused on orchestration logic.
    """
    global _graph_instance, _graph_lock

    if _graph_instance is not None and not force_recreate:
        return _graph_instance

    if _graph_lock is None:
        _graph_lock = asyncio.Lock()

    async with _graph_lock:
        if _graph_instance is not None and not force_recreate:
            return _graph_instance

        logger.info("Creating workflow graph (Router + Search Agent pattern)...")

        graph_builder = StateGraph(OrchestratorState)

        # Add nodes
        graph_builder.add_node("memory_pre_hook", memory_pre_hook)
        graph_builder.add_node("router_node", router_node)
        graph_builder.add_node("search_agent_node", search_agent_node)
        graph_builder.add_node("simple_response_node", simple_response_node)

        tools = get_orchestrator_tools()
        tool_node = ToolNode(tools)
        graph_builder.add_node("tool_node", tool_node)

        graph_builder.add_node("memory_post_hook", memory_post_hook)

        # Edges
        graph_builder.add_edge(START, "memory_pre_hook")
        graph_builder.add_edge("memory_pre_hook", "router_node")
        graph_builder.add_conditional_edges(
            "router_node",
            route_by_intent,
            {
                "search_agent": "search_agent_node",
                "simple_response": "simple_response_node",
            },
        )

        graph_builder.add_conditional_edges(
            "search_agent_node",
            should_continue_search_agent,
            {
                "tools": "tool_node",
                "end": "memory_post_hook",
            },
        )

        graph_builder.add_edge("tool_node", "search_agent_node")
        graph_builder.add_edge("simple_response_node", "memory_post_hook")
        graph_builder.add_edge("memory_post_hook", END)

        # Async checkpointer (reuse one compiled graph to avoid repeated
        # graph compilation and sqlite connection churn on hot paths).
        memory = get_memory_provider()
        checkpointer = await memory.get_async_checkpointer()
        _graph_instance = graph_builder.compile(checkpointer=checkpointer)
        logger.info("Workflow graph (Router + Search Agent) created successfully with memory checkpointer")

        return _graph_instance


def reset_graph():
    """Reset cached graph so it will be recreated on next request."""
    global _graph_instance
    _graph_instance = None
    logger.info("Graph cache reset; graph will be recreated on next invocation")
