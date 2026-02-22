# Restaurant Finder Tutorial Track

This directory is a complete, step-by-step guide to understand and evolve the system from high-level architecture down to component implementation details.

## Learning Outcomes

By the end of this tutorial track you should be able to:

- explain the end-to-end request flow from Chainlit UI to streaming API response,
- reason about orchestration behavior (routing, tool loops, memory hooks),
- modify tools, prompts, memory, and infrastructure safely,
- run quality checks (unit tests, integration tests, evaluation),
- ship production-grade changes with predictable latency and reliability.

## Prerequisites

- Python 3.11+
- `uv`
- Docker + Docker Compose
- API keys for model and search provider (`GROQ_API_KEY`, `SEARCH_API_KEY`)

## Setup (First Run)

1. Copy environment templates.

```bash
cp restaurant-finder-api/.env.example restaurant-finder-api/.env
cp restaurant-finder-ui/.env.example restaurant-finder-ui/.env
```

2. Fill required values in `restaurant-finder-api/.env`.

3. Start the stack.

```bash
cd restaurant-finder-infra
docker compose up -d --build
```

4. Verify endpoints.

- UI: `http://localhost:8000`
- API health: `http://localhost:8080/health`

## Tutorial Path

1. `tutorial/00-system-architecture.md`
2. `tutorial/01-functionalities-and-request-lifecycle.md`
3. `tutorial/02-api-service-implementation.md`
4. `tutorial/03-orchestrator-graph-implementation.md`
5. `tutorial/04-tools-and-search-implementation.md`
6. `tutorial/05-memory-model-and-configuration.md`
7. `tutorial/06-guardrails-streaming-and-observability.md`
8. `tutorial/07-ui-chainlit-integration.md`
9. `tutorial/08-infrastructure-and-operations.md`
10. `tutorial/09-testing-evaluation-and-quality-gates.md`
11. `tutorial/10-extension-playbook.md`

## Fast Navigation by Topic

- API entrypoint: `restaurant-finder-api/src/infrastructure/api.py`
- SSE and guardrail boundary: `restaurant-finder-api/src/infrastructure/streaming.py`
- Orchestrator graph: `restaurant-finder-api/src/application/orchestrator/workflow/graph.py`
- Nodes and routing logic: `restaurant-finder-api/src/application/orchestrator/workflow/nodes.py`, `restaurant-finder-api/src/application/orchestrator/workflow/edges.py`
- Tool definitions: `restaurant-finder-api/src/application/orchestrator/workflow/tools.py`
- Search backend: `restaurant-finder-api/src/application/orchestrator/workflow/agents/restaurant_data_agent.py`
- Memory provider: `restaurant-finder-api/src/infrastructure/memory.py`
- UI integration: `restaurant-finder-ui/app.py`
- Infra stack: `restaurant-finder-infra/docker-compose.yml`

## Recommended Study Order

Read each tutorial in order and run the commands inside each chapter. Avoid skipping directly to component deep dives before understanding the lifecycle chapters.
