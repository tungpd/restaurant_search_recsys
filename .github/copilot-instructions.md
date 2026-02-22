# Copilot Instructions (Restaurant Finder OSS)

## What This Repo Is
- Monorepo with three runnable components: API (`restaurant-finder-api`), UI (`restaurant-finder-ui`), and local infra/observability (`restaurant-finder-infra`).
- Main request path is UI -> `POST /invocations` -> LangGraph orchestrator -> SSE stream back to UI.

## First Files To Read
- Runtime config and env surface: `restaurant-finder-api/src/config.py`
- FastAPI boundary + SSE heartbeat wrapper: `restaurant-finder-api/src/infrastructure/api.py`
- Guardrail + SSE event shaping: `restaurant-finder-api/src/infrastructure/streaming.py`
- Graph topology and loop edges: `restaurant-finder-api/src/application/orchestrator/workflow/{graph.py,nodes.py,edges.py}`
- Tool registration (actual available tools): `restaurant-finder-api/src/application/orchestrator/workflow/tools.py`

## Non-Obvious Architecture Rules
- Guardrails are enforced at API streaming boundary, not inside graph nodes.
- `stream_response()` emits SSE JSON payloads with only these keys: `chunk`, `done`, `error`, `blocked`; keep this contract stable (`tests/test_streaming_guardrails.py`).
- `_sse_event_stream()` emits `: keep-alive` heartbeats when token gaps exceed `API_STREAM_HEARTBEAT_SECONDS` (`tests/test_api_runtime_integration.py`).
- LangGraph streaming filters by node tags to avoid leaking router/tool internals (`restaurant-finder-api/src/application/orchestrator/streaming.py`).
- Graph is cached as a singleton and compiled with an async SQLite checkpointer for latency (`workflow/graph.py` + `infrastructure/memory.py`).

## Tooling And Data Flow Conventions
- In OSS runtime, only `restaurant_data_tool` and `memory_retrieval_tool` are registered; browser/research tools exist in code but are not added to orchestrator tools.
- `restaurant_data_agent` has pooled `httpx` client, TTL cache, request coalescing, semaphore backpressure, and dedupe+ranking (`workflow/agents/restaurant_data_agent.py`).
- Memory lifecycle is symmetric: preload in `memory_pre_hook` (injects `[Memory Context: ...]` system message), persist in `memory_post_hook`.
- Prompt templates in `src/domain/prompts.py` use `{{var}}`; chains normalize to `{var}` before `ChatPromptTemplate`.

## Developer Workflows
- API dev: `cd restaurant-finder-api && uv sync --extra test && uv run python -m src.main`
- API tests/lint: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`
- UI dev: `cd restaurant-finder-ui && uv sync && uv run chainlit run app.py`
- Full stack: `cd restaurant-finder-infra && docker compose up --build`
- Evaluation (API must be running; `.env` required by Makefile): `cd restaurant-finder-api && make eval` or `make eval-categories CATEGORIES="basic_search dietary_search"`

## Change Checklist For Agents
- If you add/change env vars, update both `restaurant-finder-api/src/config.py` and `restaurant-finder-api/.env.example`.
- If you change SSE framing, update API/UI parsing expectations (`restaurant-finder-ui/app.py`) and streaming tests.
- If you change routing/tool-loop logic, run and update `tests/test_workflow_edges_and_hooks.py`.
- CI behavior to preserve: `.github/workflows/deploy-image.yml` runs `uv sync --extra test` + `uv run pytest -q` before image publish.
