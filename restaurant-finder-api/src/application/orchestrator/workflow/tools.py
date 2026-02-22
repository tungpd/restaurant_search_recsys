import json
from typing import Annotated, Literal

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool, InjectedToolArg
from loguru import logger

from src.application.orchestrator.workflow.agents.restaurant_data_agent import (
    run_restaurant_data_agent,
)
from src.application.tooling.registry import ToolRegistry
from src.config import settings
from src.domain.models import RestaurantSearchResult
from src.infrastructure.memory import get_memory_provider


@tool
async def restaurant_data_tool(
    query: str,
    cuisine: str = "",
    location: str = "",
    price_range: str = "$$",
    dietary_restrictions: list[str] | None = None,
    limit: int = 5,
) -> str:
    """
    PRIMARY TOOL - ALWAYS use this first for ANY restaurant search.

    Fast, reliable restaurant search via SearchAPI (Google Local). Returns structured
    data with ratings, reviews, addresses, phone numbers, hours, and more.

    IMPORTANT: This is your go-to tool for all restaurant searches. Only use
    browser tools (restaurant_explorer_tool) if this returns fewer than 4 results.

    Args:
        query: What restaurants to find (e.g., "best pizza near Times Square").
        cuisine: Cuisine type (Italian, Japanese, etc.).
        location: City or area to search (REQUIRED for best results).
        price_range: "$", "$$", "$$$", or "$$$$".
        dietary_restrictions: List like ["Vegetarian", "Gluten-Free"].
        limit: Max results (1-10).

    Returns:
        JSON with restaurants including ratings, addresses, hours, phone, and more.
    """
    logger.info(f"restaurant_data_tool called with: query='{query}', cuisine='{cuisine}', location='{location}', price_range='{price_range}', dietary_restrictions={dietary_restrictions}, limit={limit}")
    
    result: RestaurantSearchResult = await run_restaurant_data_agent(
        query=query,
        cuisine=cuisine,
        location=location,
        price_range=price_range,
        dietary_restrictions=dietary_restrictions or [],
        limit=limit,
    )
    
    json_result = result.model_dump_json()
    logger.info(f"restaurant_data_tool returning {len(json_result)} characters of JSON")
    return json_result


@tool
async def memory_retrieval_tool(
    query: str,
    memory_types: list[Literal["preferences", "facts", "summaries"]],
    config: Annotated[RunnableConfig, InjectedToolArg],
) -> str:
    """
    Retrieve user's stored preferences, facts, or conversation summaries.
    Use for personalization before making recommendations.

    Args:
        query: Search query for semantic matching.
        memory_types: List of types to retrieve:
            - "preferences": Dietary, cuisine, price, location preferences
            - "facts": Details from past conversations
            - "summaries": Current session context

    Returns:
        JSON with memories organized by type.
    """
    configurable = config.get("configurable", {}) if config else {}
    actor_id = configurable.get("actor_id", "user:default")
    session_id = configurable.get("thread_id", "default_session")

    logger.debug(f"Memory retrieval: query='{query}', types={memory_types}, actor={actor_id}")

    try:
        memory = get_memory_provider()
        retrieved = memory.retrieve_specific_memories(
            query=query,
            actor_id=actor_id,
            session_id=session_id,
            memory_types=memory_types,
            top_k=5,
        )

        # Format results for the agent
        formatted_results = {}
        for mem_type, items in retrieved.items():
            formatted_results[mem_type] = [
                item.get("content", str(item)) for item in items
            ]
            logger.debug(f"Retrieved {len(items)} items for '{mem_type}'")

        result_json = json.dumps(formatted_results, indent=2)

        logger.debug(f"Memory retrieval complete: {len(result_json)} chars")
        return result_json

    except Exception as e:
        logger.error(f"Memory retrieval failed: {e}")
        return json.dumps({"error": str(e), "preferences": [], "facts": [], "summaries": []})


def get_orchestrator_tools(include_browser_tools: bool | None = None) -> list:
    """
    Get the list of tools available to the orchestrator.

    Args:
        include_browser_tools: Override for browser tools inclusion.
                              If None, uses ENABLE_BROWSER_TOOLS from config.

    Returns:
        List of tools for the orchestrator to use.
    """
    _ = include_browser_tools  # browser tools removed in OSS runtime

    registry = ToolRegistry()
    registry.register(restaurant_data_tool, category="search")
    registry.register(memory_retrieval_tool, category="memory")

    if include_browser_tools:
        logger.info("Browser tools requested but disabled in OSS runtime")

    summary = registry.summary()
    logger.info(f"Tool registry initialized with {summary['total']} tools across {summary['categories']}")
    return registry.list_tools()
