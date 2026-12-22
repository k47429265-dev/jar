## 2026-12-20 — Phase 11 automatic debugging and validation (local acceptance complete)

- Added deterministic failure classification, credential-like line scrubbing, related source/test selection, strict structured source-only repair proposals, and persistent bounded repair attempt/history metadata.
- Added explicit digest/base-checked patch apply with a pre-repair recovery snapshot; tests are immutable to repair patches. Added repeat-patch and unchanged-failure detection, configurable 1–5 attempt limit, and post-apply build/test validation tracking.
- Added Project Studio diagnostics/patch review, separate apply and remote execution approvals, snapshot recovery, unresolved failure and validation status.
- Added 11 backend tests; full backend validation: **119 passed**, Ruff and format checks passed. Frontend: **20 passed**, typecheck and production build passed. No new dependency/migration; no live model or sandbox operation.
- See `PHASE_11_COMPLETION_REPORT.md` and `PHASE_11_ARCHITECTURE_REVIEW.md`. Wait for explicit approval before Phase 12.

## 2026-12-20 — Phase 10 cloud sandbox and software execution (local acceptance complete)

- Verified Phase 09 local completion before implementing the authorized next phase.
- Added E2B Python SDK adapter behind provider-neutral interfaces, exact `e2b==2.68.0` pin and regenerated uv lock. Disabled by default; requires backend-only key, explicit enablement and a configured per-run estimate threshold. No account/service activation or live operation occurred.
- Added project-only file synchronization, fixed bounded Python/Node build/test/preview plans, explicit execution approval UI/API, status/log/cancel/artifact endpoints, cost estimate, public-preview opt-in, cleanup and expiry.
- Backend **108 tests passed** with Ruff/format; frontend **19 tests passed**, typecheck and production build passed. No live cloud acceptance was performed; provider terms/billing/real sandbox behavior remain unverified. See the Phase 10 completion report and architecture review. Wait for explicit approval before Phase 11.

# Changelog

## 2026-12-20 — Phase 09 AI software development (local acceptance complete)

- Added metered structured requirements planning and file-manifest validation, template selection, acceptance checklist/architecture output, and source generation in groups of up to four files.
- Added selected-file project context, project-level saved instructions, strict path/size/content screening, preview-only proposals, before/after UI review, explicit apply confirmation, and SHA-256 stale-base protection. Generated files remain inert; API/UI label them not executed and not verified.
- Added API/service/provider-fake tests and a frontend proposal/apply workflow test; fixed startup-failure database disposal and added lifecycle regression tests. No new production dependency or migration.
- Final local validation: backend **100 tests** with Ruff/format; frontend **19 tests**, TypeScript typecheck and production build passed. No live/paid provider request or generated-code execution. Phase 09 is locally complete within this scope; do not start Phase 10 before approval.

## 2026-12-20 — Phase 08 project workspaces and file management (local acceptance complete)

- Added isolated UUID project directories, JSON project metadata, project catalog integration and a defined source/tests/documentation/snapshots/artifacts layout.
- Added bounded project APIs for file tree/read/write/search/compare, content-hash snapshots and rollback, safe ZIP import and selected-project ZIP export with operational metadata excluded.
- Added a lazily loaded project explorer and built-in text editor with multiple tabs, unsaved markers, save/compare, search, snapshots and archive actions. No production dependency or database migration added.
- Added 15 backend project tests and a frontend project editor workflow test. Backend 82 tests/Ruff/format and frontend 18 tests/typecheck/build passed. Manual visual/device/accessibility QA remains outstanding; wait for Phase 09 approval.

All notable repository changes are recorded here.

## 2026-12-20 — Phase 07 cost management and multi-model routing (local acceptance complete)

- Added a provider registry, logical roles/capability/privacy profiles, deterministic `auto` routing and model overrides; added optional paid-confirmed Gemini-compatible provider using the existing SDK.
- Added effective-dated rate records, local usage ledger and serialized budget reservations, daily/monthly/task limits, warnings, output/call caps, uncertain holds, fail-closed missing-price/config behavior and opt-in pre-output fallback.
- Added usage/policy/model/pricing APIs and integrated Usage & budgets dashboard; production paid operations remain disabled until explicit positive budgets are saved.
- Added ADR-0015, Phase 07 architecture and implementation reports, and updated current-phase/progress/roadmap/security/testing/API docs. No new production dependencies or live/paid provider calls.
- Final review rechecked official OpenAI/Gemini model, capability and pricing pages; aligned catalog context metadata and effective-dated pricing; added Gemini fake-SDK completion/stream/tool/usage tests; malformed tool outputs now retain uncertain reservations. Pricing timestamps are represented as `recorded_at`, not independently verified.
- Validation: backend Ruff and **67 tests**, fresh SQLite migration/Alembic check (16 tables), frontend **16 tests**, typecheck, production build and `git diff --check` passed. Local Phase 07 acceptance is complete. Live provider/billing and manual browser/accessibility behavior remain unverified; Phase 08 is not started.

## 2026-12-20 — Phase 05 typed tools, permissions and approvals

- Added the central typed tool registry, strict schemas, permission engine, constrained initial tools, scoped workspace read/create safeguards, credential-screened results, and execution deadlines.
- Added exact-action expiring/single-use approval records and minimal audit records in migration `20261220_0003`; integrated structured Responses function calls, tool activity/results/errors and frontend approve/reject controls.
- Updated Phase 05 reports, API/security/testing/architecture/roadmap/progress/current-phase docs and `.env.example`; explicitly left the project catalog unavailable and did not start Phase 06.
- Validation: 42 backend tests, 13 frontend tests, backend Ruff lint/format, frontend typecheck/build, Alembic upgrade/check, and `git diff --check` passed. No live provider or paid call; manual browser/device/accessibility review remains outstanding.

## 2026-12-20 — Phase 00 research baseline

- Read the complete master specification and documented a proposed technology stack, architecture, provider/cost/privacy baseline, hardware/runtime survey, decisions, roadmap, security/testing baseline, API design-only reference, known issues and continuation instructions.
- Updated the formerly minimal README and added AGENTS.md for future development sessions.
- No application code or package dependencies were added; no account, API key, cloud sandbox or paid operation was used.
- Phase 00 is reported complete as research/documentation, with live provider integration and user-machine compatibility explicitly unverified.

## 2026-12-20 — Phase 01 foundation

- Added a locked FastAPI/Pydantic Settings/Uvicorn backend with local health endpoint, loopback-only CORS checks and JSON log redaction.
- Added a React/Vite/TypeScript/Tailwind shell with real API health state, Vite proxy, retry state, error boundary, tests and production build.
- Added root runtime/credential exclusions and non-secret `.env.example`; updated setup and phase documentation.
- Backend tests (6), frontend tests (3), Ruff checks/format, TypeScript, Vite build and local Vite-to-FastAPI smoke test passed in the runner.
- Python 3.14.11 setup could not be validated because of an untrusted GitHub certificate chain in the runner; Python tests passed on 3.11.2. No provider, account, API key, sandbox or paid service was used.

## 2026-12-20 — Phase 02 database and persistence

- Added pinned SQLAlchemy 2.1.10/Alembic 1.20.1 dependencies and regenerated the backend lockfile.
- Added user-local SQLite setup, safe path validation, migration-managed settings/conversation/message schema, transactional repositories/services, bounded API pagination, and safe database errors.
- Added whitelisted settings and best-effort credential-like value rejection, plus local atomic SQLite backup preparation.
- Connected the existing UI to saved conversations/messages and confirmation preferences without adding AI/provider behavior.
- Backend tests (21), frontend tests (5), type/lint/format/build, empty migration upgrade/check/downgrade/re-upgrade, backup CLI, and real proxy/restart smoke test passed on the documented runner.

## 2026-12-20 — Phase 04 user interface and design system

- Replaced the narrow static shell with a responsive workspace, navigation, collapsible history and mobile bottom nav; retained all API-backed conversation and Phase 03 chat workflows.
- Added dark/system/light appearance saved through the safe settings endpoint, delete confirmation through Radix Alert Dialog, Lucide icons, visible focus/skip navigation, reduced-motion support, and Ctrl/Cmd+Shift+N / Ctrl/Cmd+Shift+L shortcuts.
- Added a browser-local low-resource toggle and updated Vite host behavior for managed preview access. No backend/database changes, Tauri packaging, fake status data, or provider calls.
- Added Lucide and Radix UI dependencies. Frontend 12 tests, TypeScript, production build, backend 32 tests and Ruff checks/format passed; manual device/browser accessibility QA remains outstanding. See `PHASE_04_COMPLETION_REPORT.md`.
- Stop before Phase 05 pending explicit approval.

## 2026-12-20 — Phase 03 AI provider and chat engine

- Added pinned official OpenAI Python SDK 3.74.1 behind provider-neutral normalized contracts and a deterministic fake provider.
- Added backend-only key/model configuration, model catalog readiness endpoint, bounded conversation-aware Responses streaming, safe SSE events/errors, cancellation, pre-output transient retry, and persistence only after confirmed completion. Optional model and token usage metadata is covered by an Alembic migration.
- Added streamed chat UI, model selection, stop-generation control, Markdown/code rendering, copy controls, duplicate-submit prevention, and unconfigured/error states.
- Added fake-provider/API and frontend chat tests. Final Phase 03 regression checks recorded 32 backend and 8 frontend tests passing, plus Ruff, TypeScript, production build, migration lifecycle and isolated backup CLI. Exact commands/results are in `PHASE_03_COMPLETION_REPORT.md` and `TESTING.md`.
- No API key/account/live model request/billing/paid operation was used; live provider behavior remains unverified.
- Stop before Phase 04; it is not part of this work and requires separate approval.

## 2026-12-20 — Phase 12 Memory and Knowledge Base

- Added explicit categorized user/project memories with create/search/update/delete management and a conservative explicit “remember” chat command; ordinary chat is not learned.
- Added local chunk indexing for TXT/Markdown/CSV/PDF/DOCX/XLSX, keyword search, metadata source locations/citations, document deletion, reindex-by-reupload, and bounded extractive conversation summaries.
- Added private-turn chat mode, memory/document management UI, Alembic revision `20261220_0006`, and pinned/locked `pypdf==6.9.2`. No semantic/vector dependency was added.
- Local validation: backend **130 tests**, Ruff, migration upgrade; frontend **21 tests**, TypeScript and production build; `git diff --check`. No live provider/cloud/paid operation. Manual browser/accessibility QA and live citation quality remain unverified.
- Stop before Phase 13 pending explicit user approval.

## 2026-12-20 — Phase 13 Web Research and Citations

- Added a provider-neutral search contract and optional Tavily Search API adapter with backend-only `JARVIS_TAVILY_API_KEY`, basic search, bounded results, public HTTPS source validation, deduplication, and primary-source ranking.
- Added source dates/retrieval metadata, numbered evidence citations, visible provider failures, generic staleness disclosure, and downloadable Markdown evidence reports. The app does not fetch arbitrary source URLs, synthesize an LLM answer, or persist research results.
- Added a lazy-loaded Research workspace, provider status, citation display, and report download. Added direct `httpx==0.29.0` pin; no migration required.
- Local validation: backend **140 tests**, Ruff, Alembic upgrade/check, pip check, and uv lock check; frontend **23 tests**, typecheck, and build; `git diff --check`. No live provider request/account/key/billing operation. Manual browser/accessibility QA remains unverified.
- Stop before Phase 14 pending explicit user approval.

## 2026-12-20 — Phase 15 Documents and Creative Studio

- Added local Markdown/DOCX/PPTX/XLSX/PDF/chart/diagram/poster generation, persisted async job/artifact registry, private file storage, integrity-checked download/delete APIs, and a lazy-loaded Creative Studio gallery.
- Added optional OpenAI image generation/edit behind default-off backend configuration and explicit per-task consent; provider failures never create fake downloadable files. Video is deferred until estimated-cost authorization is available; generated audio is deferred pending supported API lifecycle review.
- Added Alembic `20261220_0007` and pinned python-docx, python-pptx, openpyxl, ReportLab and Pillow.
- Validation: backend 148 tests, Ruff/format, migration exercised in isolated DB tests, lock check and pip check; frontend 32 tests, typecheck and production build; `git diff --check`. No live media/provider/billing call; browser/accessibility/office-suite QA remains outstanding.
- See Phase 15 completion and architecture review.
