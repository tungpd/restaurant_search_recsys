# 03 - Orchestrator Graph Implementation

## 1. Graph Construction

Primary file: `restaurant-finder-api/src/application/orchestrator/workflow/graph.py`.

The graph is built with `StateGraph(OrchestratorState)` and cached as a singleton.

### Why Singleton Graph

- avoids recompiling graph on hot path,
- reduces SQLite checkpointer churn,
- improves p95 latency after warmup.

## 2. State Definition

Primary file: `restaurant-finder-api/src/application/orchestrator/workflow/state.py`.

State includes:

- `messages` (with reducer append behavior),
- `customer_name`,
- `intent`,
- `tool_call_count`,
- `made_tool_calls`.

## 3. Node Topology

Nodes added in `graph.py`:

- `memory_pre_hook`
- `router_node`
- `search_agent_node`
- `simple_response_node`
- `tool_node`
- `memory_post_hook`

## 4. Edge Topology

1. `START -> memory_pre_hook`
2. `memory_pre_hook -> router_node`
3. conditional route:
   - `restaurant_search -> search_agent_node`
   - `simple/off_topic -> simple_response_node`
4. search agent conditional:
   - `tools -> tool_node`
   - `end -> memory_post_hook`
5. `tool_node -> search_agent_node` (loop)
6. `simple_response_node -> memory_post_hook`
7. `memory_post_hook -> END`

## 5. Node Responsibilities

Primary file: `restaurant-finder-api/src/application/orchestrator/workflow/nodes.py`.

### `memory_pre_hook`

- fetches recent memories (`preferences`, `facts`, `summaries`),
- composes bounded memory context string,
- injects system message at start of message list.

### `router_node`

- calls router chain,
- maps text classification to intent enum,
- defaults to `restaurant_search` if uncertain.

### `search_agent_node`

- runs tool-bound chain,
- updates tool call accounting,
- emits observability metadata per iteration.

### `simple_response_node`

- no tool calls,
- short conversational answer for greeting/off-topic/simple messages.

### `memory_post_hook`

- extracts latest user input + final assistant answer,
- persists turn via memory provider,
- emits memory success/failure events.

## 6. Routing and Tool Limit Control

Primary file: `workflow/edges.py`.

- `route_by_intent(...)`: picks search vs simple response path.
- `should_continue_search_agent(...)`: controls tool loop and limit guard.

`MAX_TOOL_CALLS_PER_TURN` comes from configuration and prevents runaway latency.

## 7. Streaming Extraction Strategy

Primary file: `restaurant-finder-api/src/application/orchestrator/streaming.py`.

Token stream filtering avoids leaking internal node outputs (router labels, tool syntax, thought tags).

It streams from response nodes only:

- `search_agent_node`
- `simple_response_node`

If token streaming fails, it falls back to buffered mode and extracts the final response.

Proceed to `tutorial/04-tools-and-search-implementation.md`.
