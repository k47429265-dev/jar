# Development progress

**Last updated:** 2026-12-20 (UTC)
**Branch:** `arena/fe383269-jar`
**Current phase:** Phase 13 — Web Research with Citations, implemented and locally automated-validated; live Tavily acceptance and manual browser QA remain unverified.
**Phase 09:** Verified complete within its documented local scope before Phase 10 implementation; see its completion report.
**Previous phase:** Phase 10 was locally complete; its limitations remain documented.
**Next phase:** Phase 14 — Voice Assistant; wait for explicit user approval.

## Prior phase verification

Phase 07 — Cost Management and Multi-Model Routing — is locally complete within its documented boundaries. It includes provider/model routing, cost reservations and usage reporting with fake-provider tests. Live provider/billing and manual UI verification remain unverified. See `PHASE_07_COMPLETION_REPORT.md`.

## Phase 08 — Project Workspaces and File Management

### Delivered

- Project metadata/catalog with unique UUID directory per project under `<data_dir>/projects/`, expected project folder layout, private file permissions where supported, and managed catalog listing for UI and `project_list` tool.
- Project create/detail/tree APIs; UI project selector and explorer; scoped UTF-8 text creation/edit/read, filename/content search, and saved-versus-current unified diff comparison.
- On-demand project editor module, multi-file tabs, unsaved-change indicators and confirmation on discarding drafts. No third-party editor dependency added.
- Snapshot create/list/restore with SHA-256 content verification and automatic pre-restore rollback snapshot.
- Selected-project ZIP export/import. Exports include eligible source, tests, documentation and summary only; omit operational project metadata, snapshots, artifacts, hidden/credential-like files and oversized files. Imports reject traversal, absolute or invalid paths, unsupported file types, symlinks, duplicate entries, invalid UTF-8/credential-like text, excessive entry counts, and file/archive size violations.
- Configurable max file size (`JARVIS_PROJECT_MAX_FILE_BYTES`, default 262144) and compressed/expanded archive bound (`JARVIS_PROJECT_MAX_ARCHIVE_BYTES`, default 25000000). Explorer marks large files; read/edit operations return controlled errors instead of application failure.
- No migration or production dependency was needed; project records use isolated local `project.json` metadata files and content lives within that project's own directory.

### Validation

- From `backend/`: `.venv/bin/ruff check app migrations tests` passed; `.venv/bin/ruff format --check app migrations tests` passed; `.venv/bin/pytest -q` **82 passed**. Added 15 project-focused tests, including endpoint flow, project isolation, paths and symlinks, large-file behavior, search, snapshot restore, compare, export filtering and ZIP validation.
- From `frontend/`: `npm test -- --reporter=dot` **18 passed** in 6 files; `npm run typecheck` passed; `npm run build` passed. Vite emitted the project workspace/editor as a separate lazy chunk.
- `git diff --check` passed after final edits. No live provider or paid request was made.

### Known limitations / follow-up

- Complete manual target-browser/device, responsive, keyboard/focus and assistive-technology QA. Automated DOM tests do not replace it.
- The editor is a built-in monospaced text area, not a full language-aware IDE; no syntax services, language tooling or external-edit conflict handling.
- Project files, metadata and snapshots are local plaintext, not encrypted at rest. Secret detection is heuristic. Do not import sensitive archives.
- Oversized files are visible but skipped by editor, search, snapshot content capture and ZIP export. Restore preserves oversized files that were not snapshotted.
- No delete/rename lifecycle, code execution, sandbox, external synchronization or unrestricted file access was added.

## Phase 09 — AI Software Development Engine

### Delivered

- Provider-backed structured requirements analysis and starter selection among responsive portfolio, task-management application, Python CLI, basic FastAPI service, or custom. The validated plan contains a summary, architecture, acceptance checklist, and safe project-relative file manifest.
- Bounded existing-file context selection and project-specific saved instructions. Context paths are validated and size-bounded before loading.
- Structured source generation in groups of at most four/64,000 bytes, with 48,000-byte total selected context, output/path/type/size validation, common credential/private-key screening, enforced dependency/README/environment-example requirements, and explicit `not_executed` / `not_verified` statuses.
- New proposal/apply endpoints and UI. Generated proposals are preview-only; a separate explicit user approval applies only listed files and uses SHA-256 base-content checks to reject stale updates. Unselected existing files cannot be replaced. No generated code execution was added.
- App lifespan cleanup fix and tests: database resources are disposed on any startup failure, without calling task-runtime shutdown against a database whose initialization did not complete.

### Final local validation

- Backend: **100 passing tests**, Ruff checks and formatting passing.
- Frontend: **19 passing Vitest tests**; TypeScript typecheck and production build passing.
- `git diff --check` passed. No live/paid provider call or generated-code execution was performed. Manual browser/device/accessibility QA and live provider output quality remain unverified; see `PHASE_09_COMPLETION_REPORT.md`.

## Phase 10 — Cloud Sandbox and Software Execution

### Delivered

- Provider-neutral sandbox abstraction plus optional E2B Python SDK adapter (`e2b==2.68.0`, locked). The integration remains disabled unless a backend-only provider key, explicit enable flag and positive per-run estimate threshold are configured.
- Bounded asynchronous execution APIs and Project Studio controls for fixed Python/Node build, test and preview operations; callers cannot submit shell commands. Requests require explicit user confirmation.
- Reuses the filtered project ZIP exporter and adds cloud-specific path/root/count/size validation. Only exportable project source, tests and documentation are synchronized. JARVIS host files, project control metadata and backend environment secrets are excluded.
- Fixed 600-second provider timeout, max one running job, bounded command/API logs, exit-status/failure reporting, estimated compute ceiling, explicit cleanup and provider expiration backstop. Preview is separately disabled by default and opts into public traffic only after explicit operator configuration.
- Optional capped Node `source/dist` artifact download and preview status/expiry handling.

### Validation and remaining gaps

- Backend: **108 tests passed**, Ruff check/format passed. Frontend: **19 tests passed**, typecheck and production build passed. Fake-provider tests verify no-live-run operation, project-only upload, fixed runtime plan, logs/status, explicit approval and cleanup.
- No provider account, key, live sandbox/build/test/preview, billable request, or paid operation occurred. Actual cloud acceptance and account terms/billing/network behavior remain unverified; service activation is not authorized. No estimate is a provider-side hard spend cap.
- Execution state/logs and artifacts are process-memory only; restart loses local status/artifact data, while E2B's fixed timeout remains the cleanup backstop. Egress DNS/shared-endpoint caveats and public preview warning are recorded in `PHASE_10_ARCHITECTURE_REVIEW.md`.
- See `PHASE_10_COMPLETION_REPORT.md`, `PHASE_10_ARCHITECTURE_REVIEW.md`, and `SANDBOX_EXECUTION_SETUP.md`.

## Phase 11 — Automatic Debugging and Validation

### Delivered

- Deterministically classifies failed build/test diagnostics, scrubs credential-like lines, caps evidence, fingerprints failures, and ranks a small related source/test context set.
- Reuses the existing metered provider registry for strict structured repair proposals. Only existing selected `source/` files can change; test files are read-only and remain in the project.
- Adds debug proposal/history/apply/validation endpoints. Proposals do not write files. Apply requires exact reviewed patch digest and base hashes, explicit approval, and a recoverable project snapshot before writing.
- Tracks attempt counts and identical patch/reused failure checks in a bounded local repair-history file; detects unchanged failure signatures and records validation outcomes. `JARVIS_DEBUG_MAX_ATTEMPTS` defaults to 3 (configurable 1–5).
- The UI reviews diagnostics and before/after patches, displays recovery snapshots and unresolved/repeated failures, and requires a separate explicit Phase 10 sandbox confirmation for each validation run. Build repairs require build plus a test run when runnable tests are declared; test repairs rerun tests. Verification is only reported when all required operations complete successfully with exit code zero.
- No generated code runs in the JARVIS host process; no new production dependency or database migration.

### Validation and remaining gaps

- Backend: **119 tests passed**, Ruff check and format passed. Eleven new repair tests cover redaction/classification, source/test boundary, scoped structured patch validation, attempt/repeat limits, snapshot/restore, project isolation, and validation status.
- Frontend: **20 tests passed**, TypeScript typecheck and production build passed. UI test covers diagnosis, review, explicit snapshot-backed apply, separate remote execution approval, and recorded verification.
- No live model call, paid request, or real sandbox execution occurred. Fake provider/sandbox responses demonstrate local protocol behavior only. Manual browser/device/accessibility QA is outstanding; provider and billing acceptance remain separately gated.
- Repair attempt history caps at 256 entries per project and is local/private; proposals are client-held until apply. A refresh can lose a not-yet-applied proposal, though its bounded attempt metadata remains.
- See `PHASE_11_COMPLETION_REPORT.md` and `PHASE_11_ARCHITECTURE_REVIEW.md`.

## Prior phases

Phases 00–06 are complete within their documented scope. Phase 07 remains locally complete with its external-provider limitations. Individual reports are linked from `CURRENT_PHASE.md` and the roadmap.

## Phase 12 — Memory and Knowledge Base

### Delivered

- Explicit user memories with four categories, personal/project scoping, search and create/update/delete management. Only a clearly leading “remember” command creates memory; private turns bypass memory creation and retrieval.
- Local indexed uploads for TXT, Markdown, CSV, PDF, DOCX and XLSX, bounded to 10 MiB input and 5 MB extracted text. Overlapping chunks store source locations. Keyword retrieval supplies a small number of source passages, and chat completions carry filename/location citations; the full source is not retransmitted per question.
- Project-specific memory and document retrieval. Deleting memory/documents removes records/chunks from search; reindex requires source re-upload because originals are not retained.
- Local extractive conversation summary refreshed after 30 persisted messages; later model context uses its bounded digest with the newest 12 turns.
- Private-turn UI/API mode skips exchange persistence, saved-memory retrieval/creation, and summary refresh. It does not suppress provider metering or independent tool-approval/audit records.
- Alembic `20261220_0006`; `pypdf==6.9.2` added to the existing runtime and lockfile. DOCX/XLSX use stdlib ZIP/XML parsing; no semantic/vector dependency added.

### Validation and limitations

- Backend: **130 tests passed**; Ruff and Alembic upgrade checks passed. Frontend: **21 tests passed**, typecheck/build passed; `git diff --check` passed.
- Keyword search is a lightweight normalized-token overlap ranker, not SQLite FTS5 or semantic retrieval. Only `.xlsx` spreadsheets are supported, not legacy `.xls`. Reindexing requires the user to upload source again; original documents are not stored. Content beyond PDF text extraction is not OCR'd, so image-only PDFs can yield no searchable text. Summary generation is extractive and heuristic, not model-authored.
- No live provider/cloud operation was used. Manual browser/accessibility/device QA remains outstanding. Details in Phase 12 completion and architecture reports.

## Phase 13 — Web Research with Citations

### Delivered

- Added optional Tavily search integration behind a provider-neutral interface, with a backend-only `JARVIS_TAVILY_API_KEY`. Search requires a configured key; the app did not create an account, enable a subscription, or make a live provider call.
- Search questions are normalized and bounded; basic search is capped at eight results with a 20-second timeout. Public HTTPS result URLs are validated and deduplicated; official/primary-source domains are heuristically prioritized. The backend never fetches arbitrary result URLs.
- The response/report includes source title, link, published/retrieval dates, bounded evidence text and relevance metadata. It marks parseable dates older than 365 days stale, missing/unparseable dates as unavailable/unassessed, and warns that conflicts are unresolved.
- Added a lazy-loaded Research workspace with provider readiness, cited source cards, visible failure state, and Markdown report download. Research results are not persisted; no model-generated synthesis or separate model call is performed.
- Added direct `httpx==0.29.0`; no migration or other runtime dependency was added.

### Validation and remaining gaps

- Backend: **140 tests passed**, Ruff check/format passed, migration upgrade/check passed with no new migration. Frontend: **23 tests passed**, TypeScript typecheck and production build passed. `git diff --check` passed.
- Provider tests use `httpx.MockTransport` and a controlled fake adapter. No live Tavily request/account/key/billing operation or external webpage fetch occurred. Real service availability, entitlement, current terms/pricing, live response shape, source diversity and relevance are unverified.
- Reports contain evidence excerpts, not synthesized answers; conflicts are not detected or resolved automatically. The 365-day stale threshold is generic; no report is stored by the backend. Manual browser/responsive/accessibility QA is outstanding.
- `.venv/bin/uv lock --check` passed (`Resolved 57 packages in 1ms`); HTTPX was already locked transitively and is now a direct runtime pin.
- See `PHASE_13_COMPLETION_REPORT.md`, `PHASE_13_ARCHITECTURE_REVIEW.md`, ADR-0021, `SECURITY.md`, and `KNOWN_ISSUES.md`.

## Phase 13 boundary (at its completion)

Phase 13 local automated acceptance was complete within the reported scope. At that phase boundary, work paused for approval before Phase 14. Phase 14 is now implemented and locally validated below; see its own boundary and reports. Live search/provider use, cloud operations and paid operations remain separately gated.


## Phase 14 — Voice Assistant

### Delivered

- Added lazy browser voice controls and narrow recognition/synthesis interfaces with no new dependency, backend endpoint, provider credential, audio persistence or migration. Push-to-talk, selected microphone track, locale choice, on-device-default recognition with explicit browser-managed-processing opt-in, transcript review and confirmation, browser TTS voice/speed choice, playback/pause/resume/interruption and optional auto-speak are implemented.
- Voice-derived messages route through the existing standard chat stream and retain selected model, metering/budget, private-turn, tool policy and approvals. Listening state and permission/device/service errors are visible. A master disable, 60-second cap, stop/error/end, conversation change and unmount release media resources; late permission results are discarded/stopped. No background recording or wake word.
- See `PHASE_14_COMPLETION_REPORT.md`, `PHASE_14_ARCHITECTURE_REVIEW.md`, ADR-0022 and `SECURITY.md`.

### Validation and limits

- Fake-provider/media component and adapter tests cover browser-API absence, selected-track/mode pass-through, reviewed-transcript submission, unavailable on-device language blocking microphone access, disable/unmount cleanup. Existing chat tests exercise standard POST/SSE, privacy, streaming and stop behavior.
- Validation: frontend TypeScript typecheck passed; 31 Vitest tests passed in 11 files; production build passed. Backend regression: 140 pytest tests passed. Repository `git diff --check` passed. Ruff, Alembic, dependency and lock checks are unchanged from Phase 13 because no backend code changed in this phase; they were not rerun here.
- Browser SpeechRecognition and `start(audioTrack)` support is limited; on-device language packs and media/browser behavior are unverified. Browser-managed recognition may send audio to browser services, and is unchecked until opt-in. Browser TTS/device processing and real transcription/playback remain unverified. No live/paid provider call or actual microphone use occurred.

**Boundary (at Phase 14 close):** Phase 14 was complete within the documented local/automated scope. The user subsequently authorized Phase 15, which is now complete; see the Phase 15 boundary below.

## Phase 15 — Documents and Creative Studio

### Delivered

- Added local Markdown, DOCX, structured PPTX, formatted XLSX, PDF, SVG chart/diagram, and PNG poster renderers with explicit input/output bounds. Spreadsheet formulas from user-provided string content are stored as literal strings.
- Added persistent artifact/job records through Alembic `20261220_0007`, an asynchronous bounded creative service, cancellation, interruption recovery, metadata and hash tracking, private app-data storage, integrity-checked download and deletion.
- Added lazy-loaded Creative Studio task UI, provider disclosure, progress/error states, artifact previews/gallery, download and delete controls.
- Added optional OpenAI Images create/edit behind both default-off backend configuration and per-task authorization. Provider failure yields a failed job with no artifact. Media cost is disclosed but not claimed to be locally hard-capped or included in the token usage ledger.
- Video generation remains deferred until a reliable estimated-cost-before-confirmation step is available. Generated audio artifacts remain deferred pending a fresh supported provider lifecycle review; Phase 14 browser speech playback remains available.
- Added pinned `python-docx==1.2.0`, `python-pptx==1.0.2`, `openpyxl==3.1.5`, `reportlab==5.1.3`, and `pillow==13.0.0`; no queue/broker or image-framework dependency was introduced.

### Validation and limitations

- Backend **148 pytest tests passed**; Ruff check and format passed; `uv lock --check` resolved 66 packages and passed; `pip check` passed. Migration `20261220_0007` was exercised through isolated database startup/migration tests.
- Frontend **32 Vitest tests passed** in 11 files; TypeScript typecheck and production build passed; Creative Studio remains lazy-loaded.
- New tests parse generated Office ZIP/XML structures and PDF text, verify spreadsheet values/formatting/formula safety and local graphics, exercise explicit authorization and provider failures, and test successful job → download → delete lifecycle.
- No live OpenAI image call, account/key setup, provider terms/pricing test, or billing operation occurred. Office compatibility outside parser-based tests, browser/accessibility/device QA and live provider behavior remain unverified. Artifacts are plaintext at rest; jobs are process-local and active tasks are failed, not resumed, on restart.
- See `PHASE_15_COMPLETION_REPORT.md`, `PHASE_15_ARCHITECTURE_REVIEW.md`, ADR-0024, and the API/security docs.

**Boundary:** Phase 15 local automated acceptance is complete within these limits. **Stop and wait for explicit approval before Phase 16.**
