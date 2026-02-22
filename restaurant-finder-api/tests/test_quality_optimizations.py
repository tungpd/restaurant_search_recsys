"""Regression tests for production-grade quality/latency hardening."""

from src.application.orchestrator.workflow.agents.restaurant_data_agent import (
    parse_search_result,
)
from src.application.orchestrator.workflow.chains import _normalize_prompt_variables


def test_normalize_prompt_variables_for_langchain_templates():
    prompt = "Hello {{customer_name}}, find {{cuisine}} in {{location}}."
    normalized = _normalize_prompt_variables(prompt)
    assert normalized == "Hello {customer_name}, find {cuisine} in {location}."


def test_parse_search_result_dedupes_and_ranks_restaurants():
    response = {
        "local_results": [
            {
                "title": "Beta Bistro",
                "rating": 4.2,
                "reviews": 220,
                "address": "1 Main St",
                "price": "$$",
            },
            {
                "title": "Alpha Pasta",
                "rating": 4.8,
                "reviews": 80,
                "address": "99 Elm St",
                "price": "$$",
            },
            {
                # Duplicate restaurant with lower quality signal.
                "title": "Alpha Pasta",
                "rating": 4.0,
                "reviews": 35,
                "address": "99 Elm St",
                "price": "$$",
            },
        ]
    }
    search_params = {
        "query": "pasta",
        "cuisine": "Italian",
        "location": "Seattle",
        "price_range": "$$",
        "dietary_restrictions": [],
        "limit": 5,
    }

    result = parse_search_result(response=response, query="pasta", search_params=search_params)

    assert result.total_results == 2
    assert len(result.restaurants) == 2
    assert result.restaurants[0].name == "Alpha Pasta"
    assert result.restaurants[1].name == "Beta Bistro"
