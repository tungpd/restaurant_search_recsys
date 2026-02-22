"""Unit tests for runtime behavior of restaurant_data_agent."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pytest

from src.application.orchestrator.workflow.agents import restaurant_data_agent as data_module


@pytest.fixture(autouse=True)
def reset_data_agent_globals():
    data_module._search_cache.clear()
    data_module._in_flight_requests.clear()
    data_module._http_client = None
    data_module._search_semaphore = None
    yield
    data_module._search_cache.clear()
    data_module._in_flight_requests.clear()
    data_module._http_client = None
    data_module._search_semaphore = None


def test_build_cache_key_normalizes_dietary_order_and_case():
    key_a = data_module._build_cache_key(
        {
            "query": "sushi",
            "cuisine": "Japanese",
            "location": "Seattle",
            "price_range": "$$",
            "dietary_restrictions": ["Vegan", " Gluten-Free "],
            "limit": 5,
        }
    )
    key_b = data_module._build_cache_key(
        {
            "query": "sushi",
            "cuisine": "Japanese",
            "location": "Seattle",
            "price_range": "$$",
            "dietary_restrictions": ["gluten-free", "vegan"],
            "limit": 5,
        }
    )

    assert key_a == key_b


@pytest.mark.asyncio
async def test_search_searchapi_coalesces_in_flight_requests(monkeypatch):
    call_count = 0

    async def _fake_fetch(_params):
        nonlocal call_count
        call_count += 1
        await asyncio.sleep(0.05)
        return {"restaurants": [{"name": "Alpha"}]}

    monkeypatch.setattr(data_module.settings, "SEARCH_CACHE_ENABLED", True)
    monkeypatch.setattr(data_module, "_fetch_searchapi", _fake_fetch)

    params = {
        "query": "sushi",
        "cuisine": "Japanese",
        "location": "Seattle",
        "price_range": "$$",
        "dietary_restrictions": [],
        "limit": 5,
    }

    result_a, result_b = await asyncio.gather(
        data_module._search_searchapi(params),
        data_module._search_searchapi(params),
    )

    assert call_count == 1
    assert result_a == result_b
    assert result_a is not result_b


@pytest.mark.asyncio
async def test_search_searchapi_cache_hit_returns_deep_copy(monkeypatch):
    fetch = AsyncMock(return_value={"restaurants": [{"name": "Alpha"}]})

    monkeypatch.setattr(data_module.settings, "SEARCH_CACHE_ENABLED", True)
    monkeypatch.setattr(data_module, "_fetch_searchapi", fetch)

    params = {
        "query": "pizza",
        "cuisine": "Italian",
        "location": "NYC",
        "price_range": "$$",
        "dietary_restrictions": [],
        "limit": 5,
    }

    first = await data_module._search_searchapi(params)
    first["restaurants"][0]["name"] = "Mutated"

    second = await data_module._search_searchapi(params)

    assert fetch.await_count == 1
    assert second["restaurants"][0]["name"] == "Alpha"


@pytest.mark.asyncio
async def test_fetch_searchapi_raises_when_api_key_missing(monkeypatch):
    monkeypatch.setattr(data_module.settings, "SEARCH_API_KEY", "")
    monkeypatch.delenv("SEARCH_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="SEARCH_API_KEY not set"):
        await data_module._fetch_searchapi({"query": "sushi", "limit": 3})


@pytest.mark.asyncio
async def test_close_restaurant_data_resources_closes_client_and_resets(monkeypatch):
    fake_client = type("Client", (), {})()
    fake_client.aclose = AsyncMock()

    data_module._http_client = fake_client
    data_module._search_semaphore = asyncio.Semaphore(3)

    await data_module.close_restaurant_data_resources()

    fake_client.aclose.assert_awaited_once()
    assert data_module._http_client is None
    assert data_module._search_semaphore is None
