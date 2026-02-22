"""
Restaurant Data Agent - direct HTTP search (SearchAPI.io or compatible).
"""

import asyncio
import copy
import json
import math
import os
import threading
import time
from typing import Any

from loguru import logger
import httpx

from src.domain.models import Restaurant, RestaurantSearchResult, PriceRange, PRICE_RANGE_MAP
from src.config import settings


_http_client: httpx.AsyncClient | None = None
_search_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_in_flight_requests: dict[str, asyncio.Task[dict[str, Any]]] = {}
_cache_lock = threading.Lock()
_search_semaphore: asyncio.Semaphore | None = None


def _get_http_client() -> httpx.AsyncClient:
    """Get a shared async client to reuse TCP/TLS connections across requests."""
    global _http_client
    if _http_client is None:
        _http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(
                timeout=settings.SEARCH_API_TIMEOUT_SECONDS,
                connect=settings.SEARCH_API_CONNECT_TIMEOUT_SECONDS,
            ),
            limits=httpx.Limits(
                max_connections=max(1, settings.HTTP_MAX_CONNECTIONS),
                max_keepalive_connections=max(1, settings.HTTP_MAX_KEEPALIVE_CONNECTIONS),
            ),
            headers={"Accept": "application/json"},
        )
    return _http_client


def _get_search_semaphore() -> asyncio.Semaphore:
    global _search_semaphore
    if _search_semaphore is None:
        _search_semaphore = asyncio.Semaphore(max(1, settings.SEARCH_MAX_IN_FLIGHT_REQUESTS))
    return _search_semaphore


def _build_cache_key(params: dict[str, Any]) -> str:
    normalized = {
        "query": str(params.get("query", "")),
        "cuisine": str(params.get("cuisine", "")),
        "location": str(params.get("location", "")),
        "price_range": str(params.get("price_range", "$$")),
        "dietary_restrictions": sorted(
            [str(item).strip().lower() for item in params.get("dietary_restrictions", [])]
        ),
        "limit": int(params.get("limit", 5)),
    }
    return json.dumps(normalized, sort_keys=True, separators=(",", ":"))


def _evict_cache_entries(now: float) -> None:
    # Remove expired entries first
    expired_keys = [key for key, (expiry, _) in _search_cache.items() if expiry <= now]
    for key in expired_keys:
        _search_cache.pop(key, None)

    # Keep cache bounded by configured max entries
    max_entries = max(1, settings.SEARCH_CACHE_MAX_ENTRIES)
    overflow = len(_search_cache) - max_entries
    if overflow > 0:
        # Evict earliest-expiring entries first
        eviction_order = sorted(_search_cache.items(), key=lambda item: item[1][0])[:overflow]
        for key, _ in eviction_order:
            _search_cache.pop(key, None)


async def _fetch_searchapi(params: dict[str, Any]) -> dict[str, Any]:
    api_key = settings.SEARCH_API_KEY or os.environ.get("SEARCH_API_KEY", "")
    base_url = settings.SEARCH_API_BASE_URL
    if not api_key:
        raise RuntimeError("SEARCH_API_KEY not set")

    query_params = {
        "api_key": api_key,
        "engine": "google_local",
        "q": params.get("query") or params.get("cuisine") or "restaurants",
        "num": str(params.get("limit", 5)),
    }
    if params.get("location"):
        query_params["location"] = params["location"]

    async with _get_search_semaphore():
        client = _get_http_client()
        resp = await client.get(base_url, params=query_params)
        resp.raise_for_status()
        return resp.json()


async def _search_searchapi(params: dict[str, Any]) -> dict[str, Any]:
    """Search SearchAPI with request coalescing and TTL cache for lower latency."""
    if not settings.SEARCH_CACHE_ENABLED:
        return await _fetch_searchapi(params)

    cache_key = _build_cache_key(params)
    now = time.monotonic()

    # Fast path: cache hit
    with _cache_lock:
        _evict_cache_entries(now)
        cached = _search_cache.get(cache_key)
        if cached is not None and cached[0] > now:
            logger.debug("Search cache hit")
            return copy.deepcopy(cached[1])

        in_flight = _in_flight_requests.get(cache_key)
        if in_flight is None:
            in_flight = asyncio.create_task(_fetch_searchapi(params))
            _in_flight_requests[cache_key] = in_flight
            owns_task = True
        else:
            logger.debug("Search request coalesced with in-flight request")
            owns_task = False

    try:
        response = await in_flight
    finally:
        if owns_task:
            with _cache_lock:
                _in_flight_requests.pop(cache_key, None)

    if owns_task:
        with _cache_lock:
            ttl_seconds = max(1, settings.SEARCH_CACHE_TTL_SECONDS)
            _search_cache[cache_key] = (time.monotonic() + ttl_seconds, response)
            _evict_cache_entries(time.monotonic())

    return copy.deepcopy(response)


# =============================================================================
# Restaurant Parsing
# =============================================================================

def parse_restaurant(data: dict) -> Restaurant:
    """
    Parse a dictionary into a Restaurant model.

    Args:
        data: Dictionary containing restaurant data from SearchAPI or compatible providers.

    Returns:
        Restaurant: Parsed restaurant object with defaults for missing fields.
    """
    price_str = data.get("price_range", "$$")
    price_range = PRICE_RANGE_MAP.get(price_str, PriceRange.MODERATE)

    # Handle rating - ensure it's a valid float
    rating = data.get("rating", 0.0)
    if isinstance(rating, str):
        try:
            rating = float(rating)
        except ValueError:
            rating = 0.0
    rating = float(rating) if rating else 0.0

    # Handle review count
    review_count = data.get("review_count", 0)
    if isinstance(review_count, str):
        review_count = int("".join(filter(str.isdigit, review_count)) or "0")
    review_count = int(review_count) if review_count else 0

    return Restaurant(
        name=data.get("name", "Unknown Restaurant"),
        cuisine_type=data.get("cuisine_type", "Various"),
        rating=rating,
        review_count=review_count,
        price_range=price_range,
        address=data.get("address", ""),
        city=data.get("city", ""),
        phone=data.get("phone", ""),
        website=data.get("website", ""),
        features=data.get("features", []),
        dietary_options=data.get("dietary_options", []),
        operating_hours=data.get("operating_hours", ""),
        reservation_available=data.get("reservation_available", False),
    )


def _convert_to_string_dict(params: dict) -> dict[str, str]:
    """Convert a dict with mixed types to dict[str, str] for search_filters."""
    result = {}
    for key, value in params.items():
        if isinstance(value, list):
            result[key] = ", ".join(str(v) for v in value) if value else ""
        else:
            result[key] = str(value)
    return result


def parse_search_result(
    response: Any,
    query: str,
    search_params: dict,
) -> RestaurantSearchResult:
    """
    Parse SearchAPI response into RestaurantSearchResult.

    Args:
        response: Response from the search provider (dict or other).
        query: Original search query.
        search_params: Search parameters used.

    Returns:
        RestaurantSearchResult with parsed restaurants.
    """
    restaurants = []

    # Convert search_params to string dict for the model
    search_filters = _convert_to_string_dict(search_params)

    # Log the response structure for debugging
    logger.debug(f"Parsing response of type: {type(response).__name__}")

    # Handle case where response is not a dict
    if not isinstance(response, dict):
        logger.warning(f"Response is not a dict: {type(response).__name__}, value: {str(response)[:500]}")
        return RestaurantSearchResult(
            query=query,
            total_results=0,
            restaurants=[],
            search_location=search_params.get("location", ""),
            search_filters=search_filters,
            data_source="searchapi",
            notes=f"Unexpected response format: {str(response)[:200]}",
        )

    # Handle nested result structure from provider adapters
    result_data = response.get("result", response)

    # If result_data is still not a dict, try to handle it
    if not isinstance(result_data, dict):
        logger.warning(f"result_data is not a dict: {type(result_data).__name__}")
        result_data = {"restaurants": [], "message": str(result_data)}

    restaurant_list = result_data.get("restaurants", [])

    # Fallback: map SearchAPI google_local "local_results" into our schema
    if not restaurant_list and isinstance(result_data.get("local_results"), list):
        for entry in result_data["local_results"]:
            if not isinstance(entry, dict):
                continue
            mapped = {
                "name": entry.get("title", "Unknown Restaurant"),
                "cuisine_type": search_params.get("cuisine", "Various"),
                "rating": entry.get("rating", 0.0),
                "review_count": entry.get("reviews") or entry.get("review_count", 0),
                "price_range": entry.get("price", search_params.get("price_range", "$$")),
                "address": entry.get("address", ""),
                "city": search_params.get("location", ""),
                "phone": entry.get("phone", ""),
                "website": entry.get("website") or entry.get("link", ""),
                "features": [],
                "dietary_options": [],
                "operating_hours": entry.get("hours", ""),
                "reservation_available": False,
            }
            restaurant_list.append(mapped)

    logger.info(f"Found {len(restaurant_list)} restaurants in response")

    for item in restaurant_list:
        if isinstance(item, dict):
            restaurants.append(parse_restaurant(item))

    restaurants = _dedupe_and_rank(restaurants)
    requested_limit = min(max(1, int(search_params.get("limit", 5))), 10)
    restaurants = restaurants[:requested_limit]

    total_found = len(restaurants)
    message = result_data.get("message", "")

    # Include search query used if available
    search_query_used = result_data.get("search_query_used", "")
    if search_query_used:
        message = f"{message} Search query: {search_query_used}"

    # Check for errors in response
    error = result_data.get("error", "")
    if error:
        message = f"{message} Error: {error}"

    return RestaurantSearchResult(
        query=query,
        total_results=total_found,
        restaurants=restaurants,
        search_location=search_params.get("location", ""),
        search_filters=search_filters,
        data_source="searchapi",
        notes=message.strip(),
    )


def _restaurant_quality_score(restaurant: Restaurant) -> float:
    """Heuristic score to improve recommendation ordering quality."""
    rating = max(0.0, min(5.0, float(restaurant.rating or 0.0)))
    review_count = max(0, int(restaurant.review_count or 0))
    return (rating * 20.0) + (math.log1p(review_count) * 3.0)


def _dedupe_and_rank(restaurants: list[Restaurant]) -> list[Restaurant]:
    """Remove obvious duplicates and return restaurants ranked by quality signal."""
    deduped: dict[tuple[str, str], Restaurant] = {}

    for restaurant in restaurants:
        key = (
            (restaurant.name or "").strip().lower(),
            (restaurant.address or "").strip().lower(),
        )
        existing = deduped.get(key)
        if existing is None or _restaurant_quality_score(restaurant) > _restaurant_quality_score(existing):
            deduped[key] = restaurant

    return sorted(deduped.values(), key=_restaurant_quality_score, reverse=True)


# =============================================================================
# Main Entry Point
# =============================================================================

async def run_restaurant_data_agent(
    query: str,
    cuisine: str | None = None,
    location: str | None = None,
    price_range: str | None = None,
    dietary_restrictions: list[str] | None = None,
    limit: int = 5,
) -> RestaurantSearchResult:
    """Search restaurants via SearchAPI using direct HTTP."""

    logger.info(f"Starting restaurant search: '{query}'")

    # Build search parameters - include query for SearchAPI
    search_params = {
        "query": query,
        "cuisine": cuisine or "",
        "location": location or "",
        "price_range": price_range or "$$",
        "dietary_restrictions": dietary_restrictions or [],
        "limit": min(max(1, limit), 10),
    }

    logger.debug(f"Search parameters: {search_params}")

    try:
        response = await _search_searchapi(search_params)
        logger.info(f"Search response type: {type(response).__name__}")
        logger.debug(f"Search response: {json.dumps(response, indent=2)[:1000] if isinstance(response, dict) else str(response)[:500]}")

        # Parse response into structured result
        result = parse_search_result(response, query, search_params)

        logger.info(f"Found {result.total_results} restaurants via SearchAPI")

        return result

    except Exception as e:
        logger.error(f"Restaurant data agent failed: {e}")

        return RestaurantSearchResult(
            query=query,
            total_results=0,
            restaurants=[],
            search_location=search_params.get("location", ""),
            search_filters=_convert_to_string_dict(search_params),
            data_source="searchapi",
            notes=f"Search error: {str(e)}",
        )


async def close_restaurant_data_resources() -> None:
    """Close shared HTTP resources used by the data agent."""
    global _http_client, _search_semaphore
    if _http_client is not None:
        await _http_client.aclose()
        _http_client = None
    _search_semaphore = None
