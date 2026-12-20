# API reference

**Status:** Phases 01–03 implement local health, persisted conversations/messages, safe preferences, and an OpenAI Responses adapter behind normalized chat contracts.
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

Returns `{ "configured": false, "provider": "openai", "default_model_id": "gpt-6-luna", "models": [{"id":"gpt-6-luna","provider":"openai","label":"gpt-6-luna","capabilities":["text","streaming"]}] }` when no key is set. `configured` is only a boolean. The backend reads `OPENAI_API_KEY`; it is never returned, sent to the browser, persisted in settings, or included in errors. The default model and allowlist can be configured using `JARVIS_OPENAI_MODEL` and JSON-list `JARVIS_OPENAI_MODELS`.

### `POST /api/v1/conversations/{conversation_id}/chat`

Body: `{ "content": "...", "model_id": "gpt-6-luna" }`. Content is bounded to 20,000 characters and common credential-like patterns are rejected. The selected model must be on the backend allowlist. The user turn is saved before provider streaming. The backend sends up to the latest 30 conversation turns, with a 60,000-character total input cap, sets Responses API `store: false`, and bounds output to 4,096 tokens.

Successful response: `Content-Type: text/event-stream`. Events are newline-delimited SSE records with JSON `data`:

- `start`: `{ "model_id": "..." }`
- `delta`: `{ "text": "..." }` (repeatable; provisional until completion)
- `completed`: `{ "message": { ... } }` with the stored assistant message and optional `model_id`, `input_tokens`, `output_tokens`.
- `error`: `{ "code": "...", "message": "...", "incomplete": true|false }`.

Only a confirmed complete response is stored as an assistant message. On an incomplete stream or client cancellation, partial assistant output is not persisted; the UI labels the visible draft accordingly. Available token usage is saved on completed assistant messages; omitted provider usage remains `null`. Connection/timeouts and selected server errors retry at most once before any output. No retry occurs after partial text. Closing/aborting the stream cancels provider iteration.

Common normalized error codes include `provider_not_configured`, `model_not_available`, `provider_authentication`, `provider_rate_limited`, `provider_unavailable`, `provider_error`, and `response_incomplete`. Provider exception text and credential material are not returned. A configured but invalid live key has not been tested in this checkout.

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

## Later-phase routes/events (not implemented)

Projects/files, tasks/tools/approvals, memory/search, usage ledger, and integrations remain future phases. The chat stream is not a durable task/event log; resumable/background execution and request IDs are not implemented.
