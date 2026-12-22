# API reference

**Status:** Phases 01–09 are locally implemented within documented boundaries. Phase 09 uses preview-first project planning/generation/apply APIs. Live provider/billing and manual browser/device/accessibility review remain unverified.
**Base path:** `/api/v1`
**Updated:** 2026-12-20.

Endpoints return JSON except the chat stream (`text/event-stream`), project ZIP export (`application/zip`), and `DELETE` (`204 No Content`). The dev API binds to loopback and accepts only configured HTTP loopback CORS origins. This is not an authenticated remote API. UUID path parameters and Pydantic bodies are validated. Database error details and submitted validation values are not returned to clients.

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

Returns `{ "configured": false, "provider": "multiple", "default_model_id": "auto", "budget_configured": false, "fallback_enabled": false, "models": [...] }` when no eligible provider/budget is available. Each model item includes qualified ID (`provider:model`), safe label, capabilities, configuration status and privacy notice. The backend reads `OPENAI_API_KEY`; Gemini additionally needs `GEMINI_API_KEY` and `JARVIS_GEMINI_PAID_BILLING_CONFIRMED=true`. Secrets are never returned, sent to the browser, persisted in settings, or included in errors. Model allowlists are `JARVIS_OPENAI_MODELS` and `JARVIS_GEMINI_MODELS` JSON lists. `configured` indicates at least one enabled model with its required backend configuration; it does not mean budget is enabled.

### `POST /api/v1/conversations/{conversation_id}/chat`

Body: `{ "content": "...", "model_id": "auto" }` (or an explicit qualified ID such as `openai:gpt-6-luna`). Content is bounded to 20,000 characters and common credential-like patterns are rejected. The model must resolve through the backend allowlist, satisfy configured capability/price checks, and have positive local daily/monthly/task limits. The user turn is saved before provider streaming. The provider adapter bounds context/output and records a pre-call budget reservation before requesting inference.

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

Task endpoints use the local task runtime and persist state in the same file-backed SQLite database. Task planning/execution is asynchronous; no task execution is tied to the lifetime of the creating HTTP request. Creation requires positive daily/monthly/task budgets and an available, priced, planning-capable configured model from the backend allowlist. Provider requests made during task planning are reserved and metered against the task scope. Automated tests use fake credentials/providers; no live provider path has been verified.

### `POST /api/v1/tasks` (202 Accepted)

Body: `{ "request": "...", "model_id": "auto" | "provider:model", "conversation_id": "optional UUID" }`. Task request text is bounded to 20,000 characters and common credential-like patterns are rejected. Positive daily/monthly/task budgets and a configured, priced, planning-capable model with tool/schema capabilities are required before a task is queued. Returns the task detail shape with initial `queued` state. An optional conversation must exist.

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

Plans are limited to 12 steps, dependencies must reference valid earlier/later plan IDs without cycles and are topologically ordered before persistence, runtime iterations are capped at 24, planning at two attempts per clarification cycle, and read-only tool retries at two. Every operation must name an enabled Phase 05 registry tool; the runtime validates its JSON arguments, scopes and approval immediately before execution. Non-read-only operations with uncertain results stop for reconciliation rather than retrying. Final summaries describe only steps completed with validated outcomes and verification flags. Phase 07 now associates provider request estimates/reservations with task IDs. See the usage endpoints below. This local ledger is not provider billing reconciliation.

## Cost management and model routing (Phase 07)

Provider keys are backend environment settings only. `OPENAI_API_KEY` enables the configured OpenAI model allowlist. Gemini requires `GEMINI_API_KEY` plus `JARVIS_GEMINI_PAID_BILLING_CONFIRMED=true`; do not use the unpaid Gemini service for task/chat content. No endpoint returns a key. Positive budgets must be configured before any paid chat/task provider call; production limits initialize to zero.

### `GET /api/v1/chat/configuration`

Returns configured/readiness state, safe model IDs/labels/capabilities/privacy notices, default `auto` routing selection, budget readiness, and fallback-enabled state. It never returns credentials.

### `GET /api/v1/usage/dashboard?limit=50`

Returns UTC daily/monthly estimated, confirmed, pending/uncertain and remaining totals; warnings; provider/model/task breakdowns; and recent provider request records. `limit` is 1–200. Token-derived amounts remain estimates. A local reservation is not a guarantee of final provider charges.

### `GET /api/v1/usage/policy` and `PATCH /api/v1/usage/policy`

GET returns budget readiness and current limits. PATCH accepts one or more of `daily_limit_usd`, `monthly_limit_usd`, `task_limit_usd`, `max_output_tokens`, `max_model_calls_per_task`, increasing `warning_thresholds`, `role_models`, `fallback_enabled`, `fallback_models`, and `complexity_threshold`. Amounts are USD decimals; production daily/monthly/task budgets must all be positive for paid calls. Model IDs are `provider:model`. An invalid model route is rejected at runtime rather than falling through to an arbitrary provider. Fallback defaults off and applies only to an eligible pre-output transient failure.

### `GET /api/v1/usage/models` and `PATCH /api/v1/usage/models/{provider}/{model_id}`

Catalog returns supported profiles, role/capability/privacy metadata, backend configuration status and active price, plus future effective prices. PATCH edits an existing allowlisted profile's enabled state, roles, capabilities, privacy label/notice, context and output metadata. This does not override the backend provider allowlist or privacy/key gates.

### `GET /api/v1/usage/pricing` and `PUT /api/v1/usage/pricing/{provider}/{model_id}`

GET returns effective-dated USD token-price entries. PUT adds a new entry with input/output/cached token rates per million, optional minimum charge, `source_url`, `effective_from`, and optional `effective_until`. Sources must use provider documentation hosts (`developers.openai.com` / `platform.openai.com` for OpenAI, `ai.google.dev` / `aistudio.google.com` for Gemini). The source URL/date are recorded; values are not independently verified and are not a quote. Unsupported/non-token costs are not silently assigned a zero cost. A provider call with no active supported USD token price is blocked.

Budget reservations serialize through the local SQLite usage-policy row, then settle from provider-reported token counts. Provider-reported tokens are still shown as estimates; confirmed invoice charges are unavailable. Calls with unknown outcome/usage retain a reservation until manually reconciled. These controls cover this one local database only, not other clients or a provider account-wide cap.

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

The managed project catalog is distinct from administrator-approved workspace roots. Project APIs accept a project UUID and a constrained project-relative text path; clients never provide a storage root or absolute filesystem path. The chat stream remains separate from durable task state.

## Project workspaces (Phase 08)

- `GET /projects` → `{items: [...]}` project metadata catalog.
- `POST /projects` with `{name, description?}` → create a project with fresh UUID and isolated directory; `201`.
- `GET /projects/{project_id}` → metadata only.
- `GET /projects/{project_id}/tree` → metadata, nested eligible file tree, file sizes/large-file warnings, and `max_file_bytes`.
- `GET /projects/{project_id}/files?path=source/main.py` → UTF-8 text content and byte count.
- `PUT /projects/{project_id}/files?path=source/main.py` with `{content}` → create or atomically update an eligible file; `200`.
- `GET /projects/{project_id}/search?q=needle&limit=50` → project-relative paths and matching line numbers; query 1–120 chars, result cap 100.
- `POST /projects/{project_id}/compare?path=...` with `{content}` → unified diff between submitted text and saved file.
- `GET /projects/{project_id}/snapshots` and `POST /projects/{project_id}/snapshots` with `{label?}` → list/create a snapshot.
- `POST /projects/{project_id}/snapshots/{snapshot_id}/restore` → integrity-check and restore, first retaining current eligible content as rollback snapshot.
- `GET /projects/{project_id}/export` → ZIP attachment containing eligible selected-project source/tests/documentation and `project_summary.md`; excludes `project.json`, snapshots, artifacts, hidden/secret-like files, and oversized files.
- `POST /projects/import?name=...&description=...` with raw `application/zip` body → validate and import into a fresh isolated project; does not honor imported project metadata/IDs.

Project files are limited to conservative UTF-8 text suffixes under `source/`, `tests/`, and `documentation/` plus the summary. Hidden names, common sensitive filenames/suffixes, symlinks, traversal, absolute paths, unsupported types, and credential-like content are rejected. Per-file size is configured by `JARVIS_PROJECT_MAX_FILE_BYTES` (default 262144, valid 1024–10485760); compressed request and expanded total archive limit use `JARVIS_PROJECT_MAX_ARCHIVE_BYTES` (default 25000000, valid 10240–100000000); imports allow at most 2000 entries; exports cap eligible files at 2000 and bound aggregate expanded content. Oversized files appear in the tree with `too_large: true` and reads/writes return `413 file_too_large`; they are omitted from search/snapshots/exports. Other stable errors include `project_not_found`, `file_not_found`, `invalid_path`, `file_not_allowed`, `invalid_archive`, `unsafe_archive`, `archive_too_large`, and `secret_detected`.

## AI software development (Phase 09)

- `PUT /projects/{project_id}/instructions` with `{ "instructions": "..." }` stores project-specific generation guidance in the local project metadata; max 4,000 characters; common credential-like values and secret assignments are rejected.
- `POST /projects/{project_id}/development/propose` with `{ "requirement": "...", "model_id": "auto", "context_paths": [], "project_instructions": null }` (last three optional) returns `{ plan, files, execution_status: "not_executed", verification_status: "not_verified" }`. The plan includes chosen starter (`portfolio`, `task_manager`, `python_cli`, `fastapi`, or `custom`), summary, architecture, an environment-required flag, acceptance checklist, and manifest. New manifests must include a startup README and template dependency manifest; when environment configuration is declared, include an environment example with safe placeholders only for sensitive variables. Generated README content is checked for startup/usage language and generated package manifests must be valid JSON. Only selected, eligible project-relative context files are sent; at most 24 files, max 12,000 bytes each and 48,000 bytes total. The model is selected through the existing allowlist, complex role, capability/privacy/price/budget gates; each metered provider call generates a plan or a group of no more than four files, bounded to 64,000 UTF-8 bytes per group. No project file is written by this endpoint.
- Each proposal file includes its project-relative path, create/update action, purpose, generated content, base content (for review), and SHA-256 of the selected existing content (or null for a new path). The manifest cannot overwrite an existing unselected path.
- `POST /projects/{project_id}/development/apply` with `{ "files": [proposal file records] }` is the explicit apply operation. It validates every path/content/base hash before writing; stale/missing/changed base files return `409 project_conflict`. Only paths in the submitted approved manifest can change. Response repeats `not_executed` and `not_verified` status. API callers must treat this request as user approval.
- Generated code is never executed or installed by JARVIS. Proposal output is held by the client, not persisted as a durable generation job. Phase 09 local acceptance is complete; live provider behavior/output quality remain unverified. Configure local budgets and provider credentials before using real generation. Do not run generated content in the host process.
