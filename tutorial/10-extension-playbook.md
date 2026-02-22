# 10 - Extension Playbook

This chapter is a practical blueprint for adding capabilities without breaking production behavior.

## 1. Add a New Intent

1. update intent description/examples in `src/domain/prompts.py` (`ROUTER_PROMPT`).
2. extend `IntentType` in `workflow/state.py`.
3. update router mapping in `workflow/nodes.py`.
4. update `route_by_intent(...)` in `workflow/edges.py`.
5. add tests for classification + route behavior.

## 2. Add a New Tool

1. implement tool function in `workflow/tools.py`.
2. use typed params and return deterministic payload shape.
3. register tool in `get_orchestrator_tools(...)`.
4. update search-agent prompt instructions so model knows when to call it.
5. add unit + integration tests.

## 3. Add a New Memory Backend

1. implement `MemoryProvider` protocol methods in a new class.
2. update `get_memory_provider()` switch in `infrastructure/memory.py`.
3. add backend-specific config in `src/config.py` and `.env.example`.
4. validate graph checkpointer compatibility.
5. add migration tests and fallback behavior tests.

## 4. Add a New Endpoint

1. define request/response model in `infrastructure/api.py`.
2. isolate business logic in application/infrastructure module.
3. add FastAPI integration tests.
4. update README and tutorial docs.

## 5. Performance Hardening Workflow

1. establish baseline (latency, error rate, throughput).
2. apply one change at a time.
3. run tests + eval + smoke stream.
4. verify no increase in guardrail false positives.
5. document final tuning values.

## 6. Safe Refactor Checklist

Before merge:

- API contract unchanged unless intentionally versioned.
- SSE event shapes unchanged for UI compatibility.
- guardrail hooks still enforced at API boundary.
- graph loop limit behavior preserved.
- `.env.example` and docs synchronized.

## 7. Suggested Next Improvements

- add first-class metrics export for API request/latency counters,
- improve Prometheus scrape config to include API metrics endpoint,
- add load-test scripts for concurrency tuning,
- add golden test fixtures for tool selection regression checks.
