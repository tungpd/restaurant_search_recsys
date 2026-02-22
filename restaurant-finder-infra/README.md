# Restaurant Finder OSS Infrastructure

This directory contains an open-source, self-hosted infrastructure stack for local and production-like operation without cloud-vendor lock-in.

## Stack Components

- `api`: Restaurant Finder FastAPI service (`restaurant-finder-api`)
- `ui`: Chainlit interface (`restaurant-finder-ui`)
- `redis`: optional low-latency cache/session backend
- `qdrant`: optional vector database for long-term semantic memory
- `jaeger`: OpenTelemetry trace backend (OTLP + UI)
- `prometheus`: metrics scraping
- `grafana`: dashboards and visualization

## Quick Start

1. Copy env files:

```bash
cp restaurant-finder-api/.env.example restaurant-finder-api/.env
cp restaurant-finder-ui/.env.example restaurant-finder-ui/.env
```

2. Set required API keys in `restaurant-finder-api/.env`:

- `GROQ_API_KEY`
- `SEARCH_API_KEY`

3. Start the full stack:

```bash
cd restaurant-finder-infra
docker compose up --build
```

4. Access services:

- API: `http://localhost:8080`
- UI: `http://localhost:8000`
- Jaeger: `http://localhost:16686`
- Prometheus: `http://localhost:9090`
- Grafana: `http://localhost:3000` (`admin` / `admin`)
- Qdrant: `http://localhost:6333`

## Notes

- The API still works without Redis/Qdrant; these services are included for scaling and future extensions.
- Tracing is configured via OTLP to Jaeger in `docker-compose.yml`.
- This stack is portable to any Docker-compatible host or Kubernetes conversion workflow.
