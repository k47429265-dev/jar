# API reference

**Status:** Phases 01–06 implement local health, persisted conversations/messages/preferences, normalized OpenAI Responses chat, typed tool dispatch, scoped workspace operations, exact-action approvals, and durable bounded tasks.
**Base path:** `/api/v1`
**Updated:** 2026-12-20.

All endpoints return JSON except the chat stream (`text/event-stream`) and `DELETE` (`204 No Content`). The dev API binds to loopback and accepts only configured HTTP loopback CORS origins. This is not an authenticated remote API. UUID path parameters and Pydantic bodies are validated. Database error details and submitted validation values are not returned to clients.

## Health

### `GET /api/v1/health`

Returns `200 { "status": "ok" }`. Confirms only that the process can serve a request; it does not make a provider call.

## Conversations

### `POST /api/v1/conversations`

Body: optional `{ "title": "..." }`; default title is `New conversation`. Titles are trimmed, required nonempty, at most 120 characters, and credential-like values are rejected. Returns `201` with conversation ID, title, and UTC creation/update timestamps.

### `GET /api/v1/conversations?limit=20&offset=0`

Returns a page ordered by last update, newest first: `{ "items": [...], "limit": 20, "offset": 0, "has_more": false }`. `limit` is 1–100; `offset` is 0–100000.

### `GET /api/v1/conversations/{conversation_id}`

Returns persisted metadata or `404 conversation_not_found`.

### `PATCH /api/v1/conversations/{conversation_id}`

Body `{ "title": "..." }`; renames in a transaction and updates `updated_at`.

### `DELETE /api/v1/conversations/{conversation_id}`

Returns `204`; deletes messages with the conversation using SQLite `ON DELETE CASCADE`. The frontend asks for confirmation according to the persisted `confirm_before_delete` preference.

## Messages

### `POST /api/v1/conversations/{conversation_id}/messages`

Body `{ "role": "user", "content": "..." }`; accepted roles are `user` and `assistant`, with `user` as default. Content must be nonempty, at most 20,000 characters, and common credential-like strings are rejected. Returns `201` with message metadata. This explicit persistence route stores only the provided text; interactive model chat uses the streaming route below.

### `GET /api/v1/conversations/{conversation_id}/messages?limit=50&offset=0`

Returns messages in chronological order with the same `{ items, limit, offset, has_more }` page envelope. Returns `404` if the parent conversation does not exist.

## Provider configuration and chat

### `GET /api/v1/chat/configuration`

Returns `{ "configured": false, "provider": "openai", "default_model_id": "gpt-6-luna", "models": [{"id":"gpt-6-luna","provider":"openai","label":"gpt-6-luna","capabilities":["text","streaming","tools"]}] }` when no key is set. `configured` is only a boolean. The backend reads `OPENAI_API_KEY`; it is never returned, sent to the browser, persisted in settings, or included in errors. The default model and allowlist can be configured using `JARVIS_OPENAI_MODEL` and JSON-list `JARVIS_OPENAI_MODELS`.

### `POST /api/v1/conversations/{conversation_id}/chat`

Body: `{ "content": "...", "model_id": "gpt-6-luna" }`. Content is bounded to 20,000 characters and common credential-like patterns are rejected. The selected model must be on the backend allowlist. The user turn is saved before provider streaming. The backend sends up to the latest 30 conversation turns, with a 60,000-character total input cap, sets Responses API `store: false`, and bounds output to 4,096 tokens.

Successful response: `Content-Type: text/event-stream`. Events are newline-delimited SSE records with JSON `data`:

- `start`: `{ "model_id": "..." }`
- `delta`: `{ "text": "..." }` (repeatable; provisional until completion)
- `tool_approval`: `{ "approval_id": "...", "tool": "...", "summary": "...", "expires_at": "..." }` for a pending limited-write action. The stream remains open while the backend waits for a human decision or expiry.
- `tool_activity`: `{ "tool": "...", "status": "completed|denied|failed", "summary": "...", "result"?: {...}, "message"?: "..." }`. Results are validated and credential-like results are withheld.
- `completed`: `{ "message": { ... } }` with the stored assistant message and optional `model_id`, `input_tokens`, `output_tokens`.
- `error`: `{ "code": "...", "message": "...", "incomplete": true|false }`.

Chat text continues to arrive as SSE deltas. Tool calls are handled sequentially with a maximum of six model turns and twelve total tool requests. Only a confirmed complete final response is stored as an assistant message; on cancellation/incomplete output partial text is not persisted. Token usage comes from the last provider turn. Pre-output connection/rate-limit failures may retry once; no retry occurs after text output. Aborting the stream cancels provider iteration.

Common normalized error codes include `provider_not_configured`, `model_not_available`, `provider_authentication`, `provider_rate_limited`, `provider_unavailable`, `provider_error`, and `response_incomplete`. Provider exception text and credential material are not returned. A configured but invalid live key has not been tested in this checkout.

## Durable task runtime (Phase 06)

Task endpoints use the local task runtime and persist state in the same file-backed SQLite database. Task planning/execution is asynchronous; no task execution is tied to the lifetime of the creating HTTP request. Create requires a configured backend provider and a model ID in the existing server-side allowlist. No provider request is made by tests unless a test explicitly injects a fake; no live provider path has been verified.

### `POST /api/v1/tasks` (202 Accepted)

Body: `{ "request": "...", "model_id": "...", "conversation_id": "optional UUID" }`. Task request text is bounded to 20,000 characters and common credential-like patterns are rejected. Returns the task detail shape with initial `queued` state. An optional conversation must exist.

### `GET /api/v1/tasks?conversation_id={uuid}&limit=30&offset=0`

Returns a paged task history, newest update first. `limit` is 1–100 and `offset` is 0–100000. `conversation_id` is optional.

### `GET /api/v1/tasks/{task_id}`

Returns persisted task request/status/current operation/result summary, plan steps, dependencies, approval summary/status, and sanitized progress events. Step arguments and raw tool results are not returned.

Task states: `queued`, `planning`, `running`, `paused`, `waiting_for_approval`, `waiting_for_input`, `verifying`, `completed`, `failed`, `cancel_requested`, `canceled`, and `reconciliation_required`.

### `POST /api/v1/tasks/{task_id}/actions`

Body `{ "action": "pause" | "resume" | "cancel" }`. Cancellation is observed at a safe checkpoint; an in-progress non-read-only operation is not reported as canceled if its result is ambiguous. Resume continues only a persisted task state.

### `POST /api/v1/tasks/{task_id}/input`

Body `{ "response": "..." }`. Accepts a bounded, credential-screened user clarification only when the task is `waiting_for_input`. Clarification and task request text are stored locally to support durable replanning.

### `POST /api/v1/tasks/{task_id}/reconcile`

Body `{ "resolution": "confirmed_completed" | "confirmed_not_completed", "evidence": "..." }`. Available only for `reconciliation_required`. The user must inspect the effect and provide a short description. Confirming completion records user verification; confirming no effect requeues the step, clears its prior approval, and asks for fresh approval when required. This is not automatic filesystem proof.

### `GET /api/v1/tasks/{task_id}/events?after_id=0`

Returns up to 200 sanitized progress events with increasing integer IDs. Clients can poll after the last received ID. The current task inspector refreshes task detail and saved progress periodically.

Plans are limited to 12 steps, dependencies must reference valid earlier/later plan IDs without cycles and are topologically ordered before persistence, runtime iterations are capped at 24, planning at two attempts per clarification cycle, and read-only tool retries at two. Every operation must name an enabled Phase 05 registry tool; the runtime validates its JSON arguments, scopes and approval immediately before execution. Non-read-only operations with uncertain results stop for reconciliation rather than retrying. Final summaries describe only steps completed with validated outcomes and verification flags. There is no task cost ledger/budget feature in Phase 06.

## Application settings

### `GET /api/v1/settings`

Returns the singleton, non-secret preferences, seeded by migration: `theme` (`system`, `light`, or `dark`) and `confirm_before_delete` (boolean), plus `updated_at`.

### `PATCH /api/v1/settings`

Updates one or both whitelisted settings. Unknown fields, empty patches, unsupported values and `null` are rejected. No credential/provider-key fields exist in this model or API.

## Error responses

- `404 conversation_not_found`: conversation does not exist.
- `409 database_conflict`: stored-data constraint conflict; no SQL or path details.
- `422 validation_error` (or safe setting/message-specific code): invalid input; body does not echo submitted values.
- `503 database_unavailable` / `settings_unavailable`: local database could not serve the operation.
- `500 database_error`: other SQLAlchemy operation failure.

Responses contain a stable `code` and safe `message`; SSE uses its own normalized event/error envelope. Request IDs are not implemented. No stack trace, SQL statement, filesystem path, provider exception text, or credential is returned.

## Phase 05 tools and approvals

The backend exposes no general-purpose tool execution endpoint. Model function requests are accepted only inside the chat route and dispatched through the registered allowlist. Current tool IDs are `current_datetime`, `calculator`, `project_list`, `workspace_list`, `workspace_read_file`, and `workspace_create_file`.

`JARVIS_ENABLED_TOOLS` is a JSON list which can further restrict registry discovery. `JARVIS_APPROVED_WORKSPACES` is a JSON list of `{ "id", "name", "path", "permissions" }` entries; paths must be absolute existing directories and scopes are `read` and/or `write`. Workspace tools are not offered to the model unless at least one configured scope supports them. File access supports a conservative text-extension allowlist, relative paths only, safe POSIX no-follow directory opens, maximum 64 KiB reads / 32 KiB creates, credential-like content screening, and create-only/no-overwrite semantics. Safe file operations fail closed on platforms without the required POSIX descriptor APIs.

`POST /api/v1/tool-approvals/{approval_id}/decision` accepts `{ "decision": "approve"|"reject" }`. A valid UUID approval ID must refer to an unexpired pending request; approval is persisted, atomically consumed once, and bound to the exact tool name and canonical validated arguments hash. Default lifetime is 300 seconds, configurable by `JARVIS_TOOL_APPROVAL_TTL_SECONDS` (30–1800). The endpoint records a decision only; the active chat stream performs any authorized execution. SQLite stores minimal approval metadata and audit digests/status/sanitized summaries, never raw arguments, file contents, or tool outputs.

Project listing currently reports unavailable with an empty project list because the project catalog is a later phase; no entries are fabricated. Workspaces are administrator-configured directories, not project/workspace CRUD. The chat stream is not a durable task/event log; resumable/background execution, request IDs, and project lifecycle endpoints are not implemented.
