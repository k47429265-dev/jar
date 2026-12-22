# Current phase

**As of:** 2026-12-20 (UTC)
**Current phase:** Phase 09 — AI Software Development Engine
**Status:** Complete within the documented automated/local acceptance scope. Live provider output and manual browser/device/accessibility QA remain unverified; see the completion report.
**Previous phase:** Phase 08 is complete within its documented local acceptance scope; manual browser, visual, accessibility, and target-device QA remain unrun.

## Phase 09 delivered

- Added a provider-backed structured requirements planner that selects among portfolio, task-manager, Python CLI, FastAPI, or custom templates; returns architecture, an acceptance checklist, and a validated manifest limited to managed project paths.
- Source files are generated in groups of at most four and 64,000 UTF-8 bytes, with strict structured output validation, 48,000-byte selected context cap, path validation, credential screening, and project-only context selection. Plans require a README and template-appropriate dependency manifest; environment examples are required when declared by the plan. Provider calls use the existing metered provider registry; no live/paid model call has been made.
- Added preview-first propose/apply APIs. Proposals do not write files. Applying requires an explicit UI action and base SHA-256 match, validates every target before writing, and updates only the approved manifest files. Output explicitly reports `not_executed` and `not_verified`; JARVIS does not execute generated code.
- Added persisted project-level instructions, a project workflow UI, context selection, architecture/checklist and before/after code review, and explicit apply confirmation.
- Added startup-failure cleanup coverage for the prior app lifecycle edge: always dispose the database engine, but only call task-runtime shutdown after migrations/catalog setup completed.

## Phase 09 validation and limitations

- Backend: **100 pytest tests passed**, Ruff lint and formatting passed. Frontend: **19 Vitest tests passed**, TypeScript typecheck and production build passed. `git diff --check` passed after final edits.
- Fake-provider acceptance fixtures exercise all four demonstration template families, concrete starter implementations, and startup/dependency/environment manifest checks. API/UI tests cover preview-before-write, explicit approval, stale-file conflicts, project instructions and unselected-file preservation. These do not prove a live model will always produce high-quality implementations.
- No live provider request or generated-code execution was performed. Actual provider schema compatibility, generated application quality and real usage costs remain unverified. Manual visual/accessibility/target-browser/device QA remains outstanding.
- Proposal state is held in browser memory and will be lost on refresh. Generation uses bounded groups/context but does not stream intermediate provider progress. An OS-level write failure during the sequential approved-file apply could leave a partially applied subset after prevalidation.
- Phase 09 is complete within this documented automated/local acceptance scope. Do not begin Phase 10 until the user approves after reviewing the detailed Phase 09 completion report.

## Prior-phase verification

Phase 07 is complete within the documented local boundary. Its provider/model routing, local cost ledger/reservations, usage UI, fake-provider coverage, and known live-provider/billing limitations are recorded in `PHASE_07_COMPLETION_REPORT.md`. Prior checkout validation was 67 backend tests and 16 frontend tests, Ruff, migration/Alembic check, typecheck, and production build. No live/paid provider request was used.

## Phase 08 delivered

- Local project catalog with unique UUID identifiers and application-owned project directories under `<data_dir>/projects/<uuid>`. Each contains `source/`, `tests/`, `documentation/`, `snapshots/`, `artifacts/`, `project.json`, and `project_summary.md`; directories and files use private modes where supported.
- Project create/list/detail/tree APIs; the existing `project_list` tool now reports the trusted managed catalog.
- Scoped UTF-8 text file creation/edit/read, recursive explorer tree, content/name search, unified-diff comparison, and multiple editor tabs with unsaved indicators. The editor module/CSS is lazy-loaded when Projects is opened; no new editor dependency was added.
- SHA-256 file manifests for snapshots and integrity-checked restore. Restore first captures the current small-file state as a rollback snapshot. Files over the configured limit remain visible with warnings and are not modified through the editor.
- ZIP import with bounded request/archive sizes and entry counts, path traversal/absolute/Windows separator checks, symlink rejection, type/extension allowlist, duplicate path rejection, UTF-8 and credential-like content screening; a fresh project identity is assigned on import.
- ZIP export includes only the selected project's eligible source/tests/documentation and summary files. It omits `project.json`, snapshots, artifacts, secrets/hidden files, and oversized files. Control metadata is distinct from generated content.
- File and archive limits are configurable via `JARVIS_PROJECT_MAX_FILE_BYTES` (default 262144, 1 KiB–10 MiB) and `JARVIS_PROJECT_MAX_ARCHIVE_BYTES` (default 25000000, 10 KiB–100 MB).

## Validation run

- Backend: Ruff lint and format checks passed; **82 pytest tests passed**, including 15 added project-service/API tests for isolation, layouts, paths/symlinks, file size warnings, search, snapshots/rollback, comparison, selected-project export, safe ZIP import, and endpoint flow.
- Frontend: **18 Vitest tests passed** in 6 files; TypeScript typecheck and Vite production build passed. The project workspace is emitted as a separate lazy chunk.
- `git diff --check` passed after final edits.
- No new production dependencies or database migrations were needed. No live provider operation was performed.

## Remaining limitations / manual steps

- Manually inspect project create/open/edit/save, multiple tabs, unsaved prompts, ZIP download/upload, snapshots/restore, responsive layout, keyboard/focus behavior, and accessibility with the target browser/device and assistive technology.
- The on-demand editor is a built-in monospaced text editor without syntax services, language tooling, or conflict detection for simultaneous edits from external processes.
- Snapshots and project history are local plaintext under the application data directory, not encrypted at rest. Credential filtering is heuristic, not a secret manager. Protect the OS account/disk and do not import sensitive archives.
- Snapshots and exports omit files larger than the configured per-file limit. Search also skips oversized files. Large files are shown with a warning rather than crashing the application.
- No project delete/rename, archive encryption, generated-code execution, external workspace synchronization, sandbox, or broad filesystem access is added. Those are outside Phase 08.
- Phase 08 API has no user authentication; retain the same-device loopback boundary. Windows-specific local filesystem behavior and race-hardening outside tested POSIX paths have not been manually verified.

**Phase boundary:** Phase 09 is complete within the documented local acceptance scope. Stop here and wait for explicit user approval before Phase 10.

See [`PHASE_08_ARCHITECTURE_REVIEW.md`](PHASE_08_ARCHITECTURE_REVIEW.md), [`PHASE_08_COMPLETION_REPORT.md`](PHASE_08_COMPLETION_REPORT.md), [`PHASE_09_ARCHITECTURE_REVIEW.md`](PHASE_09_ARCHITECTURE_REVIEW.md), [`PHASE_09_COMPLETION_REPORT.md`](PHASE_09_COMPLETION_REPORT.md), [`DECISIONS.md`](DECISIONS.md), [`ARCHITECTURE.md`](ARCHITECTURE.md), [`API_REFERENCE.md`](API_REFERENCE.md), [`SECURITY.md`](SECURITY.md), [`TESTING.md`](TESTING.md), [`PROGRESS.md`](PROGRESS.md), and [`ROADMAP.md`](ROADMAP.md).
