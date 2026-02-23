# Restaurant Finder (Open-Source Stack)

An AI-powered restaurant finder built with open-source components:

- `FastAPI` + `LangGraph` for orchestration
- `Chainlit` for chat UI
- `SearchAPI` for restaurant data retrieval
- `SQLite` for conversation memory
- `Docker Compose` for deployment
- `OpenTelemetry` + `Jaeger` + `Prometheus` + `Grafana` for observability

## Architecture

| Component | Technology | Purpose |
| --- | --- | --- |
| API runtime | FastAPI | Streaming `/invocations` + memory snapshot `/memory` endpoints |
| Orchestration | LangGraph | Router + search agent + tool loop |
| Models | OpenAI-compatible endpoint (default Groq) | Router/extraction/response generation |
| Search tool | SearchAPI HTTP | Structured restaurant results |
| Memory | SQLite (local) | Conversation facts/summaries |
| UI | Chainlit | Web chat interface |
| Infra | Docker Compose | Portable self-hosted deployment |
| Observability | OTEL + Jaeger + Prometheus + Grafana | Tracing and monitoring |

## Project Structure

```
.
├── restaurant-finder-api/
│   ├── src/
│   │   ├── application/orchestrator/
│   │   ├── domain/
│   │   ├── evaluation/
│   │   └── infrastructure/
│   ├── tests/
│   ├── Dockerfile
│   ├── Makefile
│   └── pyproject.toml
├── restaurant-finder-ui/
│   ├── app.py
│   ├── .env.example
│   └── pyproject.toml
└── restaurant-finder-infra/
    ├── docker-compose.yml
    ├── prometheus/prometheus.yml
    └── grafana/provisioning/
```

## Prerequisites

- Python 3.11+
- `uv`
- Docker + Docker Compose
- Search API key
- OpenAI-compatible model API key (default `GROQ_API_KEY`)

## Quick Start (Local)

1. Configure environment files:

```bash
cp restaurant-finder-api/.env.example restaurant-finder-api/.env
cp restaurant-finder-ui/.env.example restaurant-finder-ui/.env
```

2. Set required values in `restaurant-finder-api/.env`:

- `GROQ_API_KEY`
- `SEARCH_API_KEY`

3. Start full stack:

```bash
cd restaurant-finder-infra
docker compose up --build
```

4. Open services:

- UI: `http://localhost:8000`
- API health: `http://localhost:8080/health`
- Jaeger: `http://localhost:16686`
- Prometheus: `http://localhost:9090`
- Grafana: `http://localhost:3000`

## API-Only Development

```bash
cd restaurant-finder-api
uv sync
uv run python -m src.main
```

API runs on `http://localhost:8080`.

## UI-Only Development

```bash
cd restaurant-finder-ui
uv sync
chainlit run app.py
```

In the UI, click **View Memory** to inspect saved `preferences`, `facts`, and `summaries`
for the current `customer_name + conversation_id` in a side panel.

## Configuration Reference

### API (`restaurant-finder-api/.env`)

| Variable | Required | Description |
| --- | --- | --- |
| `GROQ_API_KEY` | Yes | Model API key |
| `GROQ_API_BASE_URL` | No | OpenAI-compatible API base URL |
| `SEARCH_API_KEY` | Yes | SearchAPI key |
| `SEARCH_API_BASE_URL` | No | Search API endpoint |
| `SEARCH_API_TIMEOUT_SECONDS` | No | Search HTTP timeout |
| `SEARCH_MAX_IN_FLIGHT_REQUESTS` | No | Max concurrent outbound search calls |
| `SEARCH_CACHE_ENABLED` | No | Enable in-process search cache |
| `ENABLE_BROWSER_TOOLS` | No | Enable optional browser exploration tools |
| `GUARDRAIL_ENABLED` | No | Enable local guardrails |
| `MEMORY_DB_PATH` | No | SQLite memory DB path |
| `MEMORY_PRELOAD_TOP_K` | No | Memory entries per category injected into context |
| `MEMORY_PRELOAD_MAX_CHARS` | No | Max memory context size per request |
| `AGENT_OBSERVABILITY_ENABLED` | No | Enable OTEL spans |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | No | OTLP endpoint (e.g. Jaeger collector) |
| `AGENT_API_URL` | No | Local API URL for evaluation utilities |
| `API_WORKERS` | No | Number of API worker processes |
| `API_LIMIT_CONCURRENCY` | No | Max concurrent API requests |
| `API_MAX_PROMPT_CHARS` | No | Request prompt length cap |
| `API_STREAM_HEARTBEAT_SECONDS` | No | SSE keepalive heartbeat interval |
| `STARTUP_WARMUP_MODELS` | No | Warm model clients on startup |
| `STARTUP_WARMUP_GRAPH` | No | Precompile orchestration graph on startup |
| `MODEL_TIMEOUT_SECONDS` | No | LLM request timeout |
| `MODEL_MAX_RETRIES` | No | LLM request retry count |

### UI (`restaurant-finder-ui/.env`)

| Variable | Required | Description |
| --- | --- | --- |
| `AGENT_API_URL` | No | API endpoint for chat invocations |

### API Memory Snapshot Endpoint

- `GET /memory`
- Query params:
  - `customer_name` (required)
  - `conversation_id` (required)
  - `limit_per_category` (optional, default `10`, max `50`)
- Returns category buckets and totals for `preferences`, `facts`, and `summaries`
  across current-session + same-user scope.

## Evaluation

The evaluation framework is OSS/local and can run against the local API endpoint.

```bash
cd restaurant-finder-api
make eval
make eval-categories CATEGORIES="basic_search dietary_search"
make eval-safety
```

## CI/CD

- `deploy-image.yml`: runs API tests, then builds and publishes API image to GHCR
- `deploy-infra.yml`: validates Docker Compose and API image build
- `destroy-infra.yml`: teardown guidance for local docker stack

## Shutdown

```bash
cd restaurant-finder-infra
docker compose down -v
```
