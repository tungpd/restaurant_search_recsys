# 08 - Infrastructure and Operations

## 1. Compose Stack

Primary file: `restaurant-finder-infra/docker-compose.yml`.

Services:

- `api` (FastAPI),
- `ui` (Chainlit),
- `redis`,
- `qdrant`,
- `jaeger`,
- `prometheus`,
- `grafana`.

## 2. Health and Dependencies

- UI depends on API health check.
- API depends on redis, qdrant, jaeger service startup.
- API health check targets `/health`.

## 3. Standard Operations

### Start

```bash
cd restaurant-finder-infra
docker compose up -d --build
```

### Status

```bash
docker compose ps
```

### Stop

```bash
docker compose down
```

### Full Cleanup

```bash
docker compose down -v
```

## 4. Port Mapping (Default)

- UI: `8000`
- API: `8080`
- Redis: `6379`
- Qdrant: `6333`, `6334`
- Jaeger UI: `16686`
- Prometheus: `9090`
- Grafana: `3000`

## 5. Port Conflict Strategy

If host ports are occupied, use an alternate compose file with remapped host ports. This repository already includes `restaurant-finder-infra/docker-compose.portfix.yml` as one such option.

Example:

```bash
cd restaurant-finder-infra
docker compose -f docker-compose.portfix.yml up -d --build
```

## 6. CI Workflows

- `.github/workflows/deploy-image.yml`: API tests + build/push image.
- `.github/workflows/deploy-infra.yml`: compose validation and API image build validation.
- `.github/workflows/destroy-infra.yml`: no-op notice for OSS/local teardown model.

## 7. Operations Checklist

Before declaring environment healthy:

1. `docker compose ps` shows API/UI healthy.
2. `GET /health` responds `{"status":"ok"}`.
3. UI receives streamed chunks for a test prompt.
4. Jaeger/Grafana are reachable if observability is enabled.

Proceed to `tutorial/09-testing-evaluation-and-quality-gates.md`.
