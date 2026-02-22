"""Integration-style tests for orchestrator tools registry.
"""

import json
import sys
import types
from unittest.mock import AsyncMock

import pytest

from src.domain.models import Restaurant, RestaurantSearchResult, PriceRange


@pytest.mark.asyncio
async def test_get_orchestrator_tools_invokes_restaurant_data_tool(monkeypatch, tmp_path):
    """Ensure the registered restaurant_data_tool executes end-to-end via the registry.

    We stub the underlying data agent to avoid network calls and verify the structured
    tool (via ainvoke) returns JSON output.
    """
    # Isolate env-dependent settings
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "memory.db"))
    monkeypatch.setenv("SEARCH_API_KEY", "test")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test")

    # Avoid circular imports in test process
    sys.modules.setdefault(
        "src.infrastructure.streaming",
        types.SimpleNamespace(stream_response=lambda *_, **__: None),
    )
    sys.modules.setdefault(
        "src.application.orchestrator.streaming",
        types.SimpleNamespace(get_streaming_response=lambda *_, **__: None),
    )

    from src.application.orchestrator.workflow import tools

    fake_result = RestaurantSearchResult(
        query="noodles",
        total_results=1,
        restaurants=[
            Restaurant(
                name="Noodle Hub",
                cuisine_type="Asian",
                rating=4.2,
                review_count=50,
                price_range=PriceRange.MODERATE,
                address="1 Main St",
                city="Testville",
                phone="555-0000",
                website=None,
                features=["delivery"],
                dietary_options=[],
                operating_hours=None,
                distance=None,
                reservation_available=False,
            )
        ],
        search_location="Testville",
        search_filters={"cuisine": "Asian"},
        data_source="searchapi",
        notes=None,
    )

    mock_agent = AsyncMock(return_value=fake_result)
    monkeypatch.setattr(tools, "run_restaurant_data_agent", mock_agent)

    available_tools = tools.get_orchestrator_tools()
    target_tool = next(t for t in available_tools if t.name == "restaurant_data_tool")

    response = await target_tool.ainvoke(
        {
            "query": "noodles",
            "cuisine": "Asian",
            "location": "Testville",
            "price_range": "$$",
            "dietary_restrictions": [],
            "limit": 3,
        }
    )

    mock_agent.assert_awaited_once_with(
        query="noodles",
        cuisine="Asian",
        location="Testville",
        price_range="$$",
        dietary_restrictions=[],
        limit=3,
    )

    parsed = json.loads(response)
    assert parsed["total_results"] == 1
    assert parsed["restaurants"][0]["name"] == "Noodle Hub"
    assert parsed["search_location"] == "Testville"
