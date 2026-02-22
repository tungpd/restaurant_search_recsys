# 09 - Testing, Evaluation, and Quality Gates

## 1. Test Layout

Primary folder: `restaurant-finder-api/tests/`.

Current suites cover:

- API runtime/integration,
- streaming and guardrail behavior,
- memory behavior,
- tool integration,
- startup lifecycle,
- workflow edges/hooks,
- quality hardening scenarios.

## 2. Test Strategy by Layer

### Unit Tests

- pure logic (routing, parsing, filtering, guardrails),
- deterministic and isolated.

### Integration Tests

- FastAPI `TestClient` for endpoint behavior,
- orchestrator + streaming interactions,
- memory and tooling wiring.

## 3. Run Commands

From `restaurant-finder-api/`:

```bash
uv sync --extra test
uv run pytest
```

Lint and formatting:

```bash
uv run ruff check .
uv run ruff format --check .
```

## 4. Makefile Shortcuts

`restaurant-finder-api/Makefile` exposes:

- `make eval`
- `make eval-categories CATEGORIES="..."`
- `make eval-safety`
- `make eval-session SESSION_ID=...`

## 5. Evaluation Framework

Primary files:

- `src/evaluation/runner.py`
- `src/evaluation/client.py`
- `src/evaluation/test_cases.py`

The evaluation layer is OSS/local and uses heuristic evaluators for:

- relevance,
- helpfulness,
- scope compliance,
- safety.

## 6. Quality Gate Recommendation

A practical pre-merge gate:

1. `pytest` passes.
2. `ruff check` and `ruff format --check` pass.
3. representative eval categories pass threshold.
4. manual smoke test of streaming in UI.

## 7. Reproducibility Practices

- avoid flaky assertions based on exact LLM wording,
- assert on structure/behavior (SSE events, status codes, routing outcomes),
- reset singletons/caches between tests (`tests/conftest.py`).

Proceed to `tutorial/10-extension-playbook.md`.
