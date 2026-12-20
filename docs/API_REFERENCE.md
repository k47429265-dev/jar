# API reference

**Status:** Phase 02 implements local health, conversation/message persistence, and safe preferences. No provider/chat engine exists.
**Base path:** `/api/v1`
**Updated:** 2026-12-20.

All endpoints are JSON except `DELETE`, which returns `204 No Content`. The dev API binds to loopback and accepts only configured HTTP loopback CORS origins. This is not an authenticated remote API. UUID path parameters and Pydantic bodies are validated. Database error details and submitted validation values are not returned to clients.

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

Body `{ "role": "user", "content": "..." }`; accepted roles are `user` and `assistant`, with `user` as default. Content must be nonempty, at most 20,000 characters, and common credential-like strings are rejected. Returns `201` with message metadata. This stores only the provided text; it does not call an AI provider or generate a response.

### `GET /api/v1/conversations/{conversation_id}/messages?limit=50&offset=0`

Returns messages in chronological order with the same `{ items, limit, offset, has_more }` page envelope. Returns `404` if the parent conversation does not exist.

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

Responses contain a stable `code` and safe `message`, but Phase 02 does not yet implement request IDs or a generalized error taxonomy. No stack trace, SQL statement, filesystem path, or driver detail is returned.

## Later-phase routes/events (not implemented)

Provider/model configuration, chat/run streaming, projects/files, tasks/tools/approvals, memory/search, usage and integrations remain future phases. Typed event envelope and error-contract expansion remain design targets; no placeholder routes are published.
