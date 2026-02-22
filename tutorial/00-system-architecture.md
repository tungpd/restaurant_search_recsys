# 00 - System Architecture

## 1. What This System Does

Restaurant Finder is an OSS AI assistant that:

- receives natural language dining requests,
- routes intent through a LangGraph workflow,
- calls search and memory tools,
- streams responses back to the UI using SSE,
- stores conversational memory in local SQLite,
- emits observability signals through OpenTelemetry.

## 2. Monorepo Structure

- `restaurant-finder-api/`: FastAPI runtime, orchestration, tools, memory, tests.
- `restaurant-finder-ui/`: Chainlit chat frontend.
- `restaurant-finder-infra/`: Docker Compose and observability stack.

## 3. Component Diagram

```mermaid
flowchart LR
    U[User Browser] --> UI[Chainlit UI\nrestaurant-finder-ui/app.py]
    UI -->|POST /invocations\nSSE stream| API[FastAPI\nrestaurant-finder-api/src/infrastructure/api.py]
    API --> ORCH[LangGraph Orchestrator\nworkflow/graph.py]
    ORCH --> TOOLS[Tools\nrestaurant_data_tool\nmemory_retrieval_tool]
    TOOLS --> SEARCH[SearchAPI HTTP]
    ORCH --> MEM[SQLite Memory\ninfrastructure/memory.py]
    API --> OTEL[OTEL Spans/Events]
    OTEL --> JAEGER[Jaeger]
    OTEL --> PROM[Prometheus]
    PROM --> GRAF[Grafana]
```

## 4. Runtime Contracts

### API Contract

- `POST /invocations`: streams SSE JSON events.
- `GET /health`: simple health signal.

### SSE Event Shapes

- `{"chunk": "..."}`
- `{"done": true}`
- `{"error": "..."}`
- `{"blocked": true, "message": "..."}`

## 5. Production Properties in Current Design

- Low latency features:
  - pooled `httpx` clients,
  - request coalescing + cache in search agent,
  - startup warmup for graph and model clients,
  - bounded concurrency settings.
- Reliability features:
  - async workflow execution,
  - guardrails at API boundary,
  - shutdown cleanup hooks,
  - health checks in Compose.
- Scalability controls:
  - `API_WORKERS`, `API_LIMIT_CONCURRENCY`, `API_BACKLOG`,
  - `SEARCH_MAX_IN_FLIGHT_REQUESTS`,
  - cache limits and TTL.

## 6. What Is OSS-Only

Runtime stack intentionally avoids cloud-vendor lock-in in core flow. The API works with OpenAI-compatible providers via base URL + key configuration.

Proceed to `tutorial/01-functionalities-and-request-lifecycle.md` for behavior-level walkthrough.
