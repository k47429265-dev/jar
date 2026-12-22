# Current phase

**As of:** 2026-12-20 (UTC)
**Current phase:** Phase 15 — Documents and Creative Studio
**Status:** Implemented and locally automated-tested. See `PHASE_15_COMPLETION_REPORT.md` and `PHASE_15_ARCHITECTURE_REVIEW.md`. Live image-provider behavior and manual browser/accessibility QA remain unverified; video is intentionally deferred until a trustworthy pre-task cost estimate is available.
**Previous phase:** Phase 14 — Voice Assistant is complete within its documented local scope; browser/device speech behavior remains unverified.
**Next phase:** Phase 16 — Scoped Browser/Desktop Assistance; stop and wait for explicit user approval.

## Phase 10 completion verification

Reviewed `PHASE_10_COMPLETION_REPORT.md`, architecture review, current project execution source/API, provider opt-in gates, and Phase 10 tests before proceeding. The sandbox adapter remains disabled by default; local validation covers the fake provider, fixed commands, project-only synchronization, status/logs, cleanup, previews/artifact API behavior and user confirmation. The full backend and frontend regression runs for Phase 11 passed. Live cloud acceptance remains outside authorization and is not represented as a passed integration test.

## Phase 11 delivered

- Added `backend/app/project_debugging.py` for deterministic build/test failure classes, bounded/redacted evidence excerpts, failure fingerprints, related-file ranking and strict structured patch validation.
- Added project-scoped debug APIs: propose from an existing failed sandbox run; view bounded repair history; explicitly apply a reviewed proposal; and record a separate post-apply build/test validation execution.
- Debug model requests reuse the metered provider registry and existing model capability/privacy/price/budget gates. Logs, filenames and project files are untrusted prompt content. Only bounded selected project source/test files are sent; test files are read-only evidence and only selected existing `source/` paths can be patched.
- Applying a patch requires explicit approval, exact proposed content/digest and matching SHA-256 base versions. A project snapshot is created before source writes. No generated source is executed in the JARVIS host. After apply, the UI requires separate confirmation to run the isolated Phase 10 build/test checks.
- Added persisted bounded project repair history with per-failure attempt counts, repeat-execution/duplicate-patch detection, unchanged-failure fingerprint tracking, validation results and snapshot IDs. `JARVIS_DEBUG_MAX_ATTEMPTS` defaults to 3 and accepts 1–5 attempts per identical failure signature. History stores metadata only, not patch bodies or raw logs.
- Build repairs require a post-repair build and, when project manifests/tests indicate runnable tests, a separate test run. Test repairs require a post-repair test run. Only successful completed checks with exit code zero can be reported verified; unresolved and repeated failures remain visible.
- Added Project Studio repair disclosure, diagnostic review, before/after source patch review, explicit apply confirmation, snapshot recovery link, required-check tracking, and visible unchanged-failure/unresolved status.
- No new runtime dependency or database migration was needed.

## Phase 11 validation

- Backend: **119 pytest tests passed**; Ruff check and format checks passed. New tests cover classification/redaction, relevant-file ranking, strict patch scope, test immutability, failure signatures, attempt limits, repeat-patch detection, snapshot/restore, explicit approval, project scope, and build/test validation tracking.
- Frontend: **20 Vitest tests passed** in 7 files; TypeScript typecheck and production build passed. UI integration covers proposal review, snapshot-backed apply, separately confirmed remote rerun, and successful recorded validation.
- The fake provider and fake sandbox records validate local contracts only; no live model or cloud build/test was run. Backend execution, privacy/cost gates, and Phase 10 provider defaults remain unchanged.
- No migration is needed; `JARVIS_DEBUG_MAX_ATTEMPTS` is validated by Pydantic settings.
- Manual browser/accessibility/device QA remains outstanding. `git diff --check` is rerun at final review.

See `PHASE_11_COMPLETION_REPORT.md`, `PHASE_11_ARCHITECTURE_REVIEW.md`, `PHASE_10_COMPLETION_REPORT.md`, `DECISIONS.md`, `SECURITY.md`, `API_REFERENCE.md`, `TESTING.md`, and `KNOWN_ISSUES.md`.

## Phase 12 delivered

- Added explicit memory categories (`preference`, `profile`, `project`, `fact`) with personal/project scopes, create/list/search/update/delete APIs, plus a Memory & Documents workspace. A leading user instruction such as “Please remember that I prefer concise answers” saves only that explicit statement; ordinary conversation is not auto-learned. Credentials are screened.
- Added bounded document upload and local indexing for UTF-8 TXT, Markdown, CSV, PDF, DOCX, and XLSX. Documents are split into overlapping bounded chunks with metadata locations (line, page, paragraph, sheet/row); full uploaded bytes are not retained. Local keyword overlap search returns source excerpts and locations; retrieved citations are added to chat answers. Large source documents are not sent wholesale with every question.
- Added user/project-scoped retrieval, document listing, deletion, and reindex-by-reupload. Deleted records/chunks leave active retrieval. Added extractive conversation summaries for long chats; requests with a summary use that digest plus the latest 12 turns.
- Added a private-turn control: the submitted and generated chat messages, memory retrieval, explicit memory creation, and conversation summary update are skipped for that exchange. Provider usage/accounting and any separate approved tool activity are not represented as erased by this control.
- Added Alembic revision `20261220_0006`, pypdf 6.9.2 (locked) for PDF text extraction; DOCX/XLSX parsing uses Python standard-library ZIP/XML.

## Phase 12 validation

- Backend: **130 pytest tests passed**; Ruff passed; migration upgrade to head passed. New tests cover explicit preference persistence across restart, query/category and project scope boundaries, document search/source locations/deletion, TXT/DOCX/XLSX/PDF parsing, chat citations, private exchange non-persistence, and explicit remember behavior.
- Frontend: **21 Vitest tests passed** in 8 files; typecheck and production build passed. Memory screens are lazy-loaded; existing chat UI includes the private-turn toggle.
- `git diff --check` passed. No live provider/cloud requests, account activation, or paid operations were made.
- Manual target-browser/device/accessibility QA and live-provider citation quality remain unverified.

See `PHASE_12_COMPLETION_REPORT.md` and `PHASE_12_ARCHITECTURE_REVIEW.md`.

## Phase 13 delivered

- Added a bounded Tavily Search API adapter behind a provider-neutral interface, with optional backend-only `JARVIS_TAVILY_API_KEY` configuration and status endpoint.
- Added query normalization/length bounds, eight-result cap, 20-second timeout, safe public HTTPS source-link validation, URL deduplication, and heuristic official/primary-source ordering.
- Collected source titles, URLs, publication dates, retrieval timestamps, relevance scores, and bounded provider-returned extracted text. The backend does not fetch arbitrary result URLs.
- Added explicit source citations and downloadable Markdown reports. The report is deterministic and evidence-first (source excerpts), not a model-generated answer; freshness dates are marked stale/unknown and conflicts explicitly unresolved.
- Added a lazy Research UI, provider readiness/errors, source date metadata, and report download. Research results are not persisted; no database migration.

## Phase 13 validation

- Backend: **140 pytest tests passed**, Ruff check/format and Alembic checks passed; migration upgrade to head detected no new operations. Frontend: **23 Vitest tests passed** in 9 files; typecheck and production build passed. `git diff --check` passed.
- Controlled fake-provider/API tests validate transport construction, URL/result handling, source metadata, citations, failures, stale labels and report generation. **No live Tavily request, account/key provisioning, subscription/billing operation, or external-page fetch was performed.**
- `httpx==0.29.0` is now a direct runtime pin, already present transitively in the lock. `.venv/bin/uv lock --check` passed (`Resolved 57 packages in 1ms`).
- Manual target-browser/device/accessibility QA, live-provider behavior/terms/price/entitlement, extraction quality and real-source relevance remain unverified.

See `PHASE_13_COMPLETION_REPORT.md`, `PHASE_13_ARCHITECTURE_REVIEW.md`, ADR-0021, `TECH_RESEARCH.md`, `API_REFERENCE.md`, `SECURITY.md`, and `KNOWN_ISSUES.md`.

## Phase 14 validation and boundary

Phase 14 was complete within its documented automated/local scope; the user subsequently authorized Phase 15. Real browser/device speech recognition, microphone permissions, playback, and manual accessibility/device QA remain unverified. No service, account, credential or billing was activated.

## Phase 14 delivered

Browser-native opt-in push-to-talk is integrated as a lazy-loaded panel in the selected conversation. It supports selected microphone capture/track, bounded locale choices, on-device-by-default recognition, explicit browser-managed processing opt-in, transcript review, existing chat stream submission, speech playback controls, visible microphone state and cleanup on disable/navigation/unmount. No new backend route, dependency, account, credential, paid provider call, audio persistence, background recording or wake word was added.

See `PHASE_14_COMPLETION_REPORT.md` and `PHASE_14_ARCHITECTURE_REVIEW.md` for implementation scope, exact validation results, current browser API limitations and unverified manual checks. Phase 15 has now been authorized, implemented and documented in its own report.


## Phase 15 delivered and validated

- Added structured local Markdown, DOCX, PPTX, XLSX, PDF, SVG chart/diagram and PNG poster rendering; persisted creative jobs and artifact metadata; private atomic artifact storage with digest validation; and gallery/list/download/delete APIs. The lazy-loaded Creative Studio provides task status, cancellation, previews and paid-provider disclosure.
- Optional OpenAI image generation/edit is disabled by default, requires backend enablement plus per-task authorization, and never creates an artifact on provider failure. Video remains disabled pending a user-visible reliable estimated-cost and authorization flow. Audio artifact generation is deferred: current provider speech endpoints/models have near-term lifecycle changes documented in `TECH_RESEARCH.md`; browser TTS remains available in Phase 14.
- Added Alembic revision `20261220_0007`; renderer libraries are pinned in `pyproject.toml` and `uv.lock`.
- Validation: backend **148 tests passed**, Ruff and format checks passed, `uv lock --check` and `pip check` passed; frontend **32 tests passed**, TypeScript and production build passed; `git diff --check` passed. Phase 15 tests validate ZIP-based Office documents, PDF text, spreadsheet data/formula safety, local graphics, provider consent/failure, and artifact API lifecycle.
- No live media call, provider/account setup, credential provisioning, billing operation, browser/device test, or manual accessibility QA occurred.

See `PHASE_15_COMPLETION_REPORT.md` and `PHASE_15_ARCHITECTURE_REVIEW.md`. **Stop and wait for explicit approval before Phase 16.**
