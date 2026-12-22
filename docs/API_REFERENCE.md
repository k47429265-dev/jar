# API reference

**Status:** Phases 01–15 are locally implemented within documented boundaries. Phase 10 cloud execution and Phase 15 image generation are optional/fail-closed; live provider/billing behavior and manual browser/device/accessibility review remain unverified.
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

Body: `{ "content": "...", "model_id": "auto", "private_mode": false, "project_id": null }` (the last two fields are optional; an explicit model ID such as `openai:gpt-6-luna` is also accepted). Content is bounded to 20,000 characters and common credential-like patterns are rejected. `private_mode: true` skips ordinary exchange persistence, memory/document retrieval and summary updates for this turn; it does not disable provider usage tracking. `project_id` opts the turn into exact-scope project-memory/document retrieval. The model must resolve through the backend allowlist, satisfy configured capability/price checks, and have positive local daily/monthly/task limits. The user turn is saved before provider streaming. The provider adapter bounds context/output and records a pre-call budget reservation before requesting inference.

Successful response: `Content-Type: text/event-stream`. Events are newline-delimited SSE records with JSON `data`:

- `start`: `{ "model_id": "...", "requested_model_id": "...", "privacy_class": "...", "memory_saved": false }`; `memory_saved` is true only when the explicit remember command stored a memory.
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

## Cloud project execution (Phase 10)

All paths below are nested under `/api/v1`. Create requests return immediately and run in a background worker; status and bounded logs can be polled while JARVIS continues serving other requests. The local API is unauthenticated and must remain loopback-only.

- `POST /projects/{project_id}/executions` body `{ "runtime": "python"|"node", "operation": "build"|"test"|"preview", "approved": true }` returns `202` and execution ID/status. `approved` must be true; this is a local UI approval boundary, not an authentication credential. Caller cannot provide a command string.
- `GET /projects/{project_id}/executions/{execution_id}` returns status, bounded logs, exit code, safe failure detail, estimated maximum cost, optional preview URL/expiry, and artifact availability. The execution must belong to the requested project.
- `POST /projects/{project_id}/executions/{execution_id}/cancel` requests cancellation only while queued/running.
- `GET /projects/{project_id}/executions/{execution_id}/artifacts` downloads a capped Node `source/dist` build archive as `.tar.gz` while available.

Runtime validation: Python build/test requires `source/requirements.txt`; tests also require files under `tests/`. Node build/test requires `source/package.json`, `source/package-lock.json`, and a declared `scripts.build`/`scripts.test` respectively. Preview requires a supported source entry point. Only eligible, safe exported project files are synchronized; maximum transfer is 250 files, 2 MB per file, 10 MB total. No backend environment variables or credentials are forwarded.

Cloud support is disabled by default. Backend environment opt-in requires `E2B_API_KEY`, `JARVIS_SANDBOX_PROVIDER=e2b`, `JARVIS_SANDBOX_ENABLED=true`, and a positive `JARVIS_SANDBOX_MAX_RUN_USD` at least as high as the current estimated 10-minute cap. Preview additionally needs `JARVIS_SANDBOX_PREVIEW_ENABLED=true`; that explicitly opts into public preview URLs until expiry. The local USD estimate is not a provider-side hard spend cap. See `SANDBOX_EXECUTION_SETUP.md` before changing these settings. No live E2B request or cloud operation was used for local tests.

Execution status/logs/artifact bytes currently live in process memory, not SQLite; at most five recent jobs are retained, artifacts/previews expire after 10 minutes, and backend restart loses the local view and downloaded artifact. Provider timeout remains the cleanup backstop. Stable errors include `approval_required`, `sandbox_disabled`, `sandbox_not_configured`, `sandbox_budget_not_configured`, `runtime_manifest_missing`, `lockfile_missing`, `tests_missing`, `unsafe_project_file`, `project_too_large`, `remote_command_failed`, `execution_not_found`, and `execution_not_active`.

## Evidence-based project repair (Phase 11)

All routes below are nested under `/api/v1/projects`. Repair works only from a failed Phase 10 build/test execution belonging to the selected project; preview runs and caller-supplied logs are not accepted. The backend classifies bounded/scrubbed execution evidence, selects a small set of source/test files, and sends that evidence to the configured metered complex-role provider. Model output is an untrusted proposal and cannot run in the JARVIS process.

- `POST /projects/{project_id}/debug/propose` body `{ "execution_id": "...", "model_id": "auto" }` returns a deterministic failure class/signature, relevant-file list, diagnosis and full-file patch for existing `source/` paths only. Tests may be sent as read-only context but can never be patched. Proposal content is not written to project files.
- `POST /projects/{project_id}/debug/apply` body `{ "attempt_id": "...", "approved": true, "files": [...] }` requires explicit approval, verifies the exact proposed patch digest and base SHA-256 values, writes a recoverable snapshot before modification, then applies only the reviewed source paths. Apply does not execute code.
- `POST /projects/{project_id}/debug/validate` body `{ "attempt_id": "...", "execution_id": "..." }` records a new, post-apply Phase 10 build/test run. Runtime, project ownership, operation and timestamp are checked. A repair is only marked verified when all required validation operations completed successfully with exit code zero. A build repair also requires a test run when the project declares runnable tests.
- `GET /projects/{project_id}/debug/history` returns bounded local repair metadata and snapshot links; patch text and raw logs are not persisted in this history.

`JARVIS_DEBUG_MAX_ATTEMPTS` configures 1–5 generation attempts per identical failure fingerprint (default 3). Reusing an execution, repeating an identical patch, stale file bases, unapproved apply, or exhausted limits fail closed. Tests are immutable to this repair flow; failed tests remain visible and are never converted to success by suppressing assertions. Files/log diagnostics are screened heuristically before provider transmission; never treat screening as a secret detector. Provider cost is handled by existing metered budget controls. Remote validation still requires a separate, explicit Phase 10 execution approval and operator-enabled sandbox; no real provider call or cloud run was used for tests.

## Memory and local knowledge (Phase 12)

Ordinary persistence stays local. Memories are user-authored or created from an explicit leading chat command (for example, “Please remember that I prefer concise answers”). Other conversation content is not automatically converted into memory. `private_mode: true` prevents the current exchange and memory operations from being persisted/retrieved; it does not suppress provider usage records or separately authorized tool audit/approval data.

- `GET /api/v1/memory?q=term&scope_type=user` returns up to 500 matching records. Scope is either `user` or `project`; project scope requires `scope_id`, and results are isolated by exact ID.
- `POST /api/v1/memory` accepts `{ "category": "preference|profile|project|fact", "content": "...", "scope_type": "user|project", "scope_id": "optional project id" }` and returns `201`. Content is 1–4,000 characters; common credential-like patterns are rejected.
- `PATCH /api/v1/memory/{memory_id}` accepts `{ "category": "...", "content": "..." }`; scope cannot be changed through this update. `DELETE /api/v1/memory/{memory_id}` returns `204`.
- `GET /api/v1/knowledge/documents?scope_type=user|project&scope_id=...` lists local index metadata and chunk counts; original upload bytes are not retained.
- `POST /api/v1/knowledge/documents?filename=...&scope_type=user|project&scope_id=...` accepts raw file bytes (not multipart). Supported suffixes: `.txt`, `.md`, `.csv`, `.pdf`, `.docx`, `.xlsx`. Maximum upload is 10 MiB and extracted text is capped at 5,000,000 characters. DOCX/XLSX use stdlib OOXML parsing; PDF uses pypdf text extraction (no OCR). Indexing emits bounded chunks with line/page/paragraph/sheet-row locations.
- `GET /api/v1/knowledge/search?q=...&scope_type=user|project&scope_id=...&limit=5` returns ranked `{document_id, filename, source_location, excerpt, score}` records. Ranking is normalized token-overlap, not semantic retrieval. Chat retrieves only a small relevant set and appends deterministic filename/location citations to completed responses.
- `DELETE /api/v1/knowledge/documents/{document_id}` deletes the document and chunk index from active retrieval. `POST /api/v1/knowledge/documents/{document_id}/reindex` accepts replacement raw bytes; source files are deliberately not retained, so reindex requires the user to supply the source again.

Long conversations (>30 stored messages) receive an automatic bounded extractive summary in SQLite; chat context is compressed to that digest plus the newest 12 messages. This does not rewrite or delete the conversation transcript. Private mode does not retrieve that summary.

Stable validation errors include `knowledge_input_invalid`; common validation responses do not echo submitted values. The API remains unauthenticated and must remain local/loopback-only. See `SECURITY.md`, `PHASE_12_COMPLETION_REPORT.md`, and `KNOWN_ISSUES.md`.

## Web research (Phase 13)

Web research is optional and disabled until the backend environment has `JARVIS_TAVILY_API_KEY`. The key is never returned to the browser. The feature sends the entered question to Tavily's hosted Search API; review provider terms/privacy and avoid sensitive queries. Requests use basic search, one question up to 500 characters, at most eight results, and 20-second timeout. Result URLs are not fetched by the JARVIS backend.

- `GET /api/v1/research/status` returns `{ "provider": "Tavily Search API", "configured": boolean, "provider_url": "https://api.tavily.com/search" }` without exposing the key.
- `POST /api/v1/research` accepts `{ "query": "..." }`. A missing key returns `503` with code `research_not_configured`. Whitespace-only input is rejected with `422`.
- Successful response includes `query`, `retrieved_at` (UTC), `sources[]`, `failure`, `report_markdown`, and `current_research`. Sources include `title`, validated public HTTPS `url`, bounded `content`, nullable `published_date`, `retrieved_at`, nullable `is_stale` and relevance `score`.
- Provider search failure returns a visible generic `failure`, no fabricated sources, and a report describing the failed retrieval. Report findings are provider text excerpts, not an LLM synthesis or verified factual answer. Publication age older than 365 days is marked stale; absent/unparseable dates are identified as unavailable/unassessed. Conflicts are not automatically reconciled.
- The UI displays linked sources and freshness information and offers a Markdown download. The backend does not persist research requests/results; save the download if needed.

Automated endpoint/provider tests use controlled fake results. No live provider request was made; real Tavily acceptance remains pending an explicitly authorized configured test. See `PHASE_13_COMPLETION_REPORT.md`, `PHASE_13_ARCHITECTURE_REVIEW.md`, and `SECURITY.md`.

## Browser voice (Phase 14)

No voice-specific backend endpoint is introduced. Browser capture/transcription happens through the opt-in frontend controls. After explicit transcript review, recognized text uses the existing `POST /api/v1/conversations/{conversation_id}/chat` SSE contract, including the normal model ID and `private_mode` fields; no alternate authorization or tool path exists. Browser speech synthesis is also client-side. See `PHASE_14_COMPLETION_REPORT.md` for browser support and privacy limitations.

## Creative Studio and artifacts (Phase 15)

Creative operations are available through a local asynchronous job API and a separate file-backed artifact registry. JSON payload content is bounded to 250,000 UTF-8 bytes; output bytes are limited by `JARVIS_CREATIVE_MAX_ARTIFACT_BYTES` (default 20,000,000; configured 100,000–50,000,000). Job task count and rendering operations are bounded. The service does not accept output filesystem paths.

- `GET /api/v1/creative/status` reports local image provider enablement/configuration/model, a cost/data-transfer disclosure, and `video_generation_enabled: false`. It never returns credentials.
- `POST /api/v1/creative/jobs` returns `202` with `{ "kind": "markdown|docx|pptx|xlsx|pdf|chart|diagram|poster|image|image_edit", "title": "...", "payload": {...}, "source_artifact_id": "optional UUID", "paid_authorized": false }`. `kind` and title are validated; extra body fields are rejected. Local payload examples are exposed in the UI.
- Local kinds render deterministically. Document kinds accept bounded section/table data; presentations accept bounded structured slides; spreadsheets accept sheets/headers/rows; charts and diagrams accept structured values/edges; posters accept bounded dimensions and colors. Invalid structured input marks the queued job failed or is rejected before enqueue, depending on validation stage.
- `image` payload requires a bounded `prompt`; `image_edit` additionally requires `source_artifact_id` of a locally stored supported raster image. These kinds require both `JARVIS_IMAGE_GENERATION_ENABLED=true`, a configured OpenAI key and `paid_authorized: true`. Otherwise the request returns a typed 403/503 error and no provider request is made. The task consent is not a provider-side price cap; review current provider charges/account limits first. No image call is made by automated tests.
- `GET /api/v1/creative/jobs?limit=50` lists up to 100 recent jobs; `GET /api/v1/creative/jobs/{job_id}` returns status (`queued|running|succeeded|failed|canceled`), progress, safe error and optional artifact ID. `POST /api/v1/creative/jobs/{job_id}/cancel` cancels queued/running work. Active jobs are marked failed after service restart because queued payloads are not persisted.
- `GET /api/v1/artifacts?limit=50&offset=0` returns metadata page and `has_more`; `GET /api/v1/artifacts/{artifact_id}` returns one registry record. Metadata includes filename, media type, byte length, SHA-256, kind, creation time, provider/template metadata and relative download URL.
- `GET /api/v1/artifacts/{artifact_id}/download` streams local bytes as an attachment after file existence, size and SHA-256 verification; it returns `nosniff` and `no-store` headers. `DELETE /api/v1/artifacts/{artifact_id}` returns `204` and removes both registry metadata and local bytes.
- Provider failures are recorded as failed jobs; they do not create placeholder or fake artifacts. Video is not implemented. Provider-generated audio files are deferred; Phase 14 browser TTS is not an artifact API.

Stable error codes include `media_provider_not_configured`, `paid_media_confirmation_required`, `invalid_content`, `artifact_not_found`, `artifact_missing`, `artifact_integrity_failed`, `provider_empty_result`, and `image_provider_failed`. This API has no authentication and must remain loopback-only. See ADR-0024, `PHASE_15_COMPLETION_REPORT.md`, `PHASE_15_ARCHITECTURE_REVIEW.md`, and `SECURITY.md`.
