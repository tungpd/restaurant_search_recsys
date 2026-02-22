# 02 - API Service Implementation

## 1. Entrypoint and Server Settings

Primary file: `restaurant-finder-api/src/main.py`.

`run()` configures uvicorn with values from `src/config.py`:

- `API_HOST`, `API_PORT`
- `API_WORKERS`
- `API_TIMEOUT_KEEP_ALIVE_SECONDS`
- `API_LIMIT_CONCURRENCY`
- `API_BACKLOG`

This is your first performance control layer.

## 2. FastAPI Surface

Primary file: `restaurant-finder-api/src/infrastructure/api.py`.

### Data Model

`InvocationRequest` enforces:

- non-empty `prompt`,
- bounded prompt length (`API_MAX_PROMPT_CHARS`),
- optional `conversation_id` and `customer_name`.

### Endpoints

- `POST /invocations`: creates and returns stream.
- `GET /health`: returns `{"status": "ok"}`.

## 3. Startup and Shutdown Lifecycle

### Startup (`@app.on_event("startup")`)

Calls `initialize_infrastructure()` in `src/infrastructure/startup.py`.

Initialization order:

1. observability manager,
2. guardrail manager,
3. memory provider,
4. optional warmup (models + graph).

### Shutdown (`@app.on_event("shutdown")`)

Attempts graceful cleanup for:

- memory provider,
- shared search HTTP resources,
- browser sessions,
- observability final event.

## 4. SSE Mechanics

`_sse_event_stream(...)` wraps the generator with heartbeat handling.

- waits for next chunk with timeout = `API_STREAM_HEARTBEAT_SECONDS`,
- emits `: keep-alive` comment on timeout,
- keeps load balancers and clients from dropping idle connection.

## 5. Streaming Response Headers

`invoke(...)` returns `StreamingResponse` with:

- `Cache-Control: no-cache, no-transform`
- `Connection: keep-alive`
- `X-Accel-Buffering: no`

These headers reduce buffering and preserve stream behavior.

## 6. Error Behavior

- request setup error -> JSON 500 payload `{ "error": "..." }`,
- client cancellation -> logs and rethrows cancellation,
- stream-level internal errors are handled inside `stream_response(...)`.

## 7. Hands-On Verification

From `restaurant-finder-api/`:

```bash
uv run python -m src.main
```

In another terminal:

```bash
curl -N -X POST http://localhost:8080/invocations \
  -H "Content-Type: application/json" \
  -d '{"prompt":"Find ramen in Seattle","customer_name":"Alex"}'
```

You should see `data: {"chunk": ...}` lines followed by `data: {"done": true}`.

Proceed to `tutorial/03-orchestrator-graph-implementation.md`.
