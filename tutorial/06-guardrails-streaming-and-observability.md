# 06 - Guardrails, Streaming, and Observability

## 1. Guardrails at API Boundary

Primary file: `restaurant-finder-api/src/infrastructure/guardrails.py`.

Current implementation provides lightweight local protections:

- offensive term checks,
- PII masking (email/phone),
- block/modify/allow outcomes.

## 2. Input vs Output Guardrails

### Input (`apply_input_guardrail`)

- blocks if offensive content is detected,
- masks PII before orchestration.

### Output (`apply_output_guardrail`)

- masks PII in outgoing content,
- blocks unsafe generated chunks.

Guardrail integration is in `src/infrastructure/streaming.py`, not inside graph nodes.

## 3. Streaming Pipeline Details

`stream_response(...)` performs:

1. session context setup,
2. `request.start` event,
3. input guardrail evaluation,
4. orchestrator chunk stream,
5. per-chunk output guardrail,
6. final output guardrail on combined text,
7. `request.complete` or `request.error` event.

## 4. Why Node Filtering Matters

Primary file: `src/application/orchestrator/streaming.py`.

LangGraph token streams can include internal node outputs. The streaming layer filters to user-facing nodes and strips internal patterns/tags.

Without this filter, users can see internal classification/tool-call artifacts.

## 5. Observability Manager

Primary file: `src/infrastructure/observability.py`.

Features:

- session ID baggage propagation,
- custom span context manager,
- step event recording with metadata,
- no-op behavior when OTEL disabled.

## 6. Operational Checks

When debugging production behavior:

1. confirm startup warmup result in logs,
2. verify `request.start` -> `workflow.*` -> `request.complete` events,
3. inspect blocked events for false positives,
4. verify stream emits heartbeat if model call is long.

Proceed to `tutorial/07-ui-chainlit-integration.md`.
