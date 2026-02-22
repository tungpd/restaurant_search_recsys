# 01 - Functionalities and Request Lifecycle

## 1. Core Functionalities

### User-Facing

- restaurant search and recommendations,
- personalization via conversation memory,
- streaming responses in near real time,
- safe handling of harmful/off-topic requests.

### System-Facing

- intent routing,
- controlled tool-call loop (ReAct style),
- memory preload and post-turn persistence,
- trace/event emission for observability.

## 2. End-to-End Sequence

```mermaid
sequenceDiagram
    participant User
    participant UI as Chainlit UI
    participant API as FastAPI /invocations
    participant Stream as stream_response
    participant Graph as LangGraph
    participant Tool as Tools
    participant Mem as Memory

    User->>UI: Ask restaurant question
    UI->>API: POST /invocations {prompt, customer_name, conversation_id}
    API->>Stream: create async SSE generator
    Stream->>Stream: apply_input_guardrail
    Stream->>Graph: get_streaming_response(...)
    Graph->>Mem: memory_pre_hook
    Graph->>Graph: router_node
    Graph->>Tool: search_agent_node -> tool_node loop (if needed)
    Graph->>Mem: memory_post_hook
    Graph-->>Stream: response chunks
    Stream->>Stream: apply_output_guardrail per chunk
    Stream-->>API: SSE events
    API-->>UI: streamed text
    UI-->>User: rendered response
```

## 3. Step-by-Step Walkthrough

1. `restaurant-finder-ui/app.py` receives message in `@cl.on_message`.
2. UI calls API endpoint set by `AGENT_API_URL`.
3. `restaurant-finder-api/src/infrastructure/api.py` validates payload.
4. API returns `StreamingResponse` wrapping `_sse_event_stream(...)`.
5. `stream_response(...)` in `infrastructure/streaming.py`:
   - sets session context,
   - runs input guardrail,
   - calls orchestrator stream,
   - runs output guardrail on chunks,
   - emits final `done` event.
6. Orchestrator path:
   - memory pre-hook injects context,
   - router classifies intent,
   - either simple response or search-agent loop,
   - memory post-hook persists turn.
7. UI parses `data: ...` lines and incrementally renders `chunk` values.

## 4. Routing Behavior

- `restaurant_search` -> tool-enabled search agent.
- `simple` -> direct LLM response.
- `off_topic` -> simple response path with polite redirection.

Routing decision logic lives in `workflow/edges.py` and `workflow/nodes.py`.

## 5. Tool Loop Behavior

`should_continue_search_agent(...)` in `workflow/edges.py` controls loop continuation.

- if latest AI message includes tool calls and call budget not exhausted: continue,
- otherwise: end and move to memory post-hook,
- if tool limit exceeded: inject graceful fallback response and stop.

## 6. Failure and Recovery Paths

- guardrail block -> emits `blocked` and ends safely,
- stream exception -> emits `error` payload,
- missing/invalid prompt -> HTTP 400 from API boundary,
- startup dependency issue -> API health may fail until initialized.

Proceed to `tutorial/02-api-service-implementation.md` for API-level deep dive.
