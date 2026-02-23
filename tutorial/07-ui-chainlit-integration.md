# 07 - UI and Chainlit Integration

## 1. UI Entry File

Primary file: `restaurant-finder-ui/app.py`.

This file handles:

- chat settings initialization,
- conversation ID lifecycle,
- SSE line parsing,
- incremental token rendering,
- on-demand memory visualization via Chainlit action callback.

## 2. Session Lifecycle

### Chat Start (`@cl.on_chat_start`)

- asks for `customer_name`,
- generates `conversation_id` UUID,
- stores both in `cl.user_session`.

### Message Handling (`@cl.on_message`)

- builds payload:
  - `prompt`,
  - `customer_name`,
  - `conversation_id`,
- opens SSE stream to API endpoint,
- updates UI token-by-token.

### Memory Action (`@cl.action_callback("view_memory")`)

- reads current `customer_name` + `conversation_id` from `cl.user_session`,
- fetches `GET /memory` from API using the same base URL as `AGENT_API_URL`,
- renders grouped memory snapshot (`preferences`, `facts`, `summaries`) in a side panel.

## 3. SSE Parsing Logic

`_local_sse_lines(...)` yields stripped lines from response stream.

`_invoke_agent(...)`:

- accepts only lines starting with `data: `,
- parses JSON payload,
- handles nested SSE payload edge case,
- appends `chunk` values to stream output,
- finalizes message when stream ends.

## 4. Error Handling in UI

- API HTTP errors -> user-visible status message,
- connection failures -> explicit local API unavailable message,
- generic exceptions -> fallback message.

## 5. Configuration

Primary environment variable:

- `AGENT_API_URL` in `restaurant-finder-ui/.env`.

Default points to `http://localhost:8080/invocations`.

The UI derives memory endpoint URL from this value (for example:
`http://localhost:8080/memory`).

## 6. API Memory Snapshot Contract

- Endpoint: `GET /memory`
- Query params:
  - `customer_name` (required)
  - `conversation_id` (required)
  - `limit_per_category` (optional, default `10`, max `50`)
- Response includes:
  - `actor_id`, `conversation_id`, `limit_per_category`
  - `totals` and `memories` buckets for `preferences`, `facts`, `summaries`
  - per-item `source` label: `current_session` or `same_user`

## 7. Customization Ideas

- add user preferences widget fields (dietary, budget, city),
- add message-level telemetry overlay for debugging,
- add retry action for transient network failures.

Proceed to `tutorial/08-infrastructure-and-operations.md`.
