# 05 - Memory, Model, and Configuration

## 1. Configuration Source of Truth

Primary file: `restaurant-finder-api/src/config.py`.

All runtime behavior should be controlled via this settings model.

### Important Config Groups

- API runtime: workers, concurrency, backlogs, heartbeat.
- Model runtime: IDs, timeout, retries, API base URL/key.
- Search runtime: HTTP pool, timeouts, cache, in-flight limits.
- Memory runtime: backend selector, DB path, preload limits.
- Guardrails and observability switches.

## 2. Memory Provider

Primary file: `restaurant-finder-api/src/infrastructure/memory.py`.

Current backend: SQLite (`ShortTermMemory`) with WAL mode and lock contention controls.

### Data Stored per Turn

- `summaries`: assistant output,
- `facts`: user input.

### Retrieval Patterns

- `retrieve_memories(...)`: default three categories,
- `retrieve_specific_memories(...)`: targeted retrieval for tools.

### Checkpointer Integration

`get_async_checkpointer()` returns LangGraph `AsyncSqliteSaver` used when compiling workflow graph.

## 3. Memory Hooks in Workflow

- pre-hook injects bounded memory context as a system message,
- post-hook persists latest turn side effects,
- failures are logged but non-fatal to user response path.

## 4. Model Client Management

Primary file: `restaurant-finder-api/src/infrastructure/model.py`.

`get_model(...)` uses cached `_build_model(...)` clients keyed by model ID, temperature, credentials, timeout, retry settings.

This avoids expensive re-instantiation on every request.

### Model Roles

- `ROUTER` model: deterministic classification,
- `ORCHESTRATOR` model: main response + tool decisions,
- `EXTRACTION` model: structured extraction tasks.

## 5. Environment File Synchronization

If you add or change settings:

1. update `src/config.py`,
2. update `restaurant-finder-api/.env.example` (or UI `.env.example`),
3. update docs that mention behavior.

## 6. Practical Tuning Workflow

1. baseline latency with current defaults.
2. tune one variable at a time:
   - `API_WORKERS`,
   - `API_LIMIT_CONCURRENCY`,
   - `SEARCH_MAX_IN_FLIGHT_REQUESTS`,
   - `HTTP_MAX_CONNECTIONS`.
3. validate no regression in tests and eval quality.
4. record final values in environment configuration docs.

Proceed to `tutorial/06-guardrails-streaming-and-observability.md`.
