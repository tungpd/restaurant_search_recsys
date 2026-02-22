"""Unit tests for orchestration tools.
"""

import json
import sys
import types
from unittest.mock import AsyncMock

import pytest

from src.domain.models import Restaurant, RestaurantSearchResult, PriceRange


@pytest.mark.asyncio
async def test_restaurant_data_tool_returns_json_and_invokes_agent(monkeypatch):
    """restaurant_data_tool should invoke the agent and return JSON payload."""
    # Avoid circular imports by stubbing streaming modules before importing tools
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
        query="tacos",
        total_results=1,
        restaurants=[
            Restaurant(
                name="El Gato",
                cuisine_type="Mexican",
                rating=4.5,
                review_count=120,
                price_range=PriceRange.MODERATE,
                address="123 Main St",
                city="Austin",
                phone="555-1234",
                website="https://example.com",
                features=["patio"],
                dietary_options=["Vegetarian"],
                operating_hours="10-22",
                distance="1 mi",
                reservation_available=True,
            )
        ],
        search_location="Austin",
        search_filters={"cuisine": "Mexican", "price_range": "$$"},
        data_source="searchapi",
        notes=None,
    )

    mock_agent = AsyncMock(return_value=fake_result)
    monkeypatch.setattr(tools, "run_restaurant_data_agent", mock_agent)

    response = await tools.restaurant_data_tool.ainvoke(
        {
            "query": "tacos",
            "cuisine": "Mexican",
            "location": "Austin",
            "price_range": "$$",
            "dietary_restrictions": ["Vegetarian"],
            "limit": 5,
        }
    )

    mock_agent.assert_awaited_once_with(
        query="tacos",
        cuisine="Mexican",
        location="Austin",
        price_range="$$",
        dietary_restrictions=["Vegetarian"],
        limit=5,
    )

    parsed = json.loads(response)
    assert parsed["query"] == "tacos"
    assert parsed["total_results"] == 1
    assert parsed["restaurants"][0]["name"] == "El Gato"
    assert parsed["search_location"] == "Austin"
    assert parsed["search_filters"]["price_range"] == "$$"


@pytest.mark.asyncio
async def test_restaurant_data_tool_defaults_and_normalizes(monkeypatch):
    """Defaults should be applied when optional arguments are omitted."""
    # Avoid circular imports by stubbing streaming modules before importing tools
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
        query="sushi",
        total_results=0,
        restaurants=[],
        search_location="Tokyo",
        search_filters={},
        data_source="searchapi",
    )

    mock_agent = AsyncMock(return_value=fake_result)
    monkeypatch.setattr(tools, "run_restaurant_data_agent", mock_agent)

    response = await tools.restaurant_data_tool.ainvoke(
        {
            "query": "sushi",
            "location": "Tokyo",
        }
    )

    mock_agent.assert_awaited_once_with(
        query="sushi",
        cuisine="",
        location="Tokyo",
        price_range="$$",
        dietary_restrictions=[],
        limit=5,
    )

    parsed = json.loads(response)
    assert parsed["total_results"] == 0
    assert parsed["restaurants"] == []
    assert parsed["search_location"] == "Tokyo"
