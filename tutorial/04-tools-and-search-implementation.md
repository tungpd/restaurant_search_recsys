# 04 - Tools and Search Implementation

## 1. Tool Registry Layer

Primary files:

- `restaurant-finder-api/src/application/orchestrator/workflow/tools.py`
- `restaurant-finder-api/src/application/tooling/registry.py`

`ToolRegistry` provides:

- tool registration with metadata,
- category grouping (`search`, `memory`),
- summary introspection for logs.

## 2. Active Tools in OSS Runtime

### `restaurant_data_tool`

- primary structured restaurant search tool,
- calls `run_restaurant_data_agent(...)`,
- returns JSON payload string for model consumption.

### `memory_retrieval_tool`

- retrieves specific memory types on demand,
- uses `RunnableConfig` injected data for `actor_id` and `thread_id`,
- returns JSON grouped by memory type.

## 3. Search Data Agent Internals

Primary file: `restaurant-finder-api/src/application/orchestrator/workflow/agents/restaurant_data_agent.py`.

### Low-Latency Design Elements

- shared async `httpx` client,
- request timeout + connect timeout controls,
- connection pool controls,
- bounded semaphore for in-flight outbound requests,
- in-memory TTL cache,
- in-flight request coalescing.

### Request Coalescing Pattern

If multiple identical searches arrive before first response completes, they share one task instead of fan-out duplicate outbound calls.

### Parsing and Ranking

The agent:

1. normalizes provider response,
2. maps local results into `Restaurant` model,
3. deduplicates by `(name, address)`,
4. ranks by heuristic score (`rating + log(review_count)`),
5. trims to requested limit.

## 4. Browser-Based Agents (Available but Not in Main Toolset)

Primary files:

- `.../agents/restaurant_explorer_agent.py`
- `.../agents/restaurant_research_agent.py`

These perform HTTP+HTML based exploration and extraction. In current OSS tool registry, only `restaurant_data_tool` and `memory_retrieval_tool` are registered for default orchestrator flow.

## 5. How to Add a New Tool (Safe Pattern)

1. implement tool function with `@tool` in `workflow/tools.py`.
2. keep args typed and minimal.
3. call infra/domain service, not ad-hoc network logic in tool body.
4. return stable JSON string or clear textual result.
5. register tool in `get_orchestrator_tools(...)`.
6. add tests in `restaurant-finder-api/tests/`:
   - unit test for tool function,
   - integration test for tool selection behavior.

## 6. Performance Cautions

- avoid creating per-call HTTP client instances,
- avoid unbounded cache dictionaries,
- keep tool output compact (prompt budget),
- enforce explicit timeouts for each external call.

Proceed to `tutorial/05-memory-model-and-configuration.md`.
