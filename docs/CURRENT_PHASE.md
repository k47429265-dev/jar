# Current phase

**As of:** 2026-12-20
**Current phase:** Phase 05 — Typed Tools, Permissions and Approvals
**Status:** Implemented and locally validated. No live/paid provider request was made. Manual target-device/browser/accessibility review remains outstanding.
**Next phase:** Phase 06 — Bounded Durable Agent Runtime (not started)
**Gate:** Stop here. Do not start Phase 06 without a separate explicit request.

## Phase 05 implementation

- Added a central typed Pydantic tool registry with strict input/output validation, deterministic schemas, enable/disable discovery, bounded arguments, risk labels, backend permission requirements and per-tool execution deadlines.
- Registered current local time, bounded arithmetic calculator, truthful project listing (unavailable/empty until a real project catalog exists), approved workspace listing, selected text-file reading, and no-overwrite text-file creation. There is no shell, arbitrary Python, network fetch, or project fabrication.
- Added settings for enabled tools, explicit workspace roots/read/write scopes, and 30–1800 second approval lifetime. File operations use relative path/name/extension allowlists, POSIX descriptor-relative no-follow opens, bounded UTF-8 text, credential-like screening, and `O_EXCL` creation. Unsupported platforms fail closed for file operations.
- Added provider-neutral structured function-call handling in the OpenAI Responses adapter; text deltas still stream, the backend dispatches only validated registered tools, and loops are capped at six model turns.
- Added SQLite migration `20261220_0003` for pending exact-action approvals and operational audit records. Limited file creation emits a human confirmation request; approval is bound to tool name plus canonical validated argument hash, expires, and is atomically consumed once. The model cannot approve its own request.
- Added sanitized tool activity/results/errors and approve/reject controls to the chat UI. Audit records store only action digest, tool/risk/outcome, timestamp and safe summary; raw arguments, tool results and file contents are not persisted to the audit table.

## Validation performed

- Backend: **43 pytest tests passed**, including Phase 01–04 regressions and Phase 05 registry, calculator, workspace, approval, audit, timeout, and fake-provider structured chat tests.
- Backend Ruff: `ruff check app migrations tests` and `ruff format --check app migrations tests` passed.
- Alembic: upgraded to head; `alembic check` reported no new operations.
- Frontend: **13 Vitest tests passed**; TypeScript typecheck and Vite production build passed.
- `git diff --check` passed.
- No real OpenAI key/account/provider call or paid request was used; no workspace beyond temporary test directories was granted.

## Limitations

- The project catalog is not implemented; the project-listing tool reports unavailable and returns no invented projects.
- Workspaces are explicitly administrator-configured existing directories, not the future project/workspace manager. Paths are not exposed in workspace-list results.
- File tools rely on race-safe POSIX descriptor APIs and fail closed on unsupported platforms (currently Windows); no Windows-native safe handle implementation was tested.
- Async timeouts bound the returned result, but Python cannot forcibly terminate a synchronous worker thread already blocked in an OS call. Built-in operations are small and bounded; network-mounted paths are not recommended.
- The local API is unauthenticated and must remain same-device/loopback-only. Approvals are not a remote authorization mechanism.
- No live provider schema/entitlement verification, real-browser/axe/screen-reader audit, or manual target-device verification was done.
- Approvals expire; old records are not background-pruned. There is no durable/resumable task system, usage ledger, budget reservation, or restart recovery.

See [`PHASE_05_COMPLETION_REPORT.md`](PHASE_05_COMPLETION_REPORT.md), [`ARCHITECTURE.md`](ARCHITECTURE.md), [`API_REFERENCE.md`](API_REFERENCE.md), [`SECURITY.md`](SECURITY.md), [`TESTING.md`](TESTING.md), [`PROGRESS.md`](PROGRESS.md), and [`ROADMAP.md`](ROADMAP.md).
