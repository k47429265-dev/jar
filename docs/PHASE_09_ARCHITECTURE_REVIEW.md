# Phase 09 architecture review — AI Software Development Engine

**Date:** 2026-12-20 UTC
**Scope:** Review of the Phase 09 changes against the master specification and the current Phase 01–08 architecture.
**Decision:** Accept the implementation within the automated/local scope in the completion report. Keep Phase 10 gated.

## 1. Architecture fit

Phase 09 reuses the local modular monolith, existing project service/API, existing provider-neutral tool-call contract, and existing metered `ProviderRegistry`. It adds one focused planning/generation service (`backend/app/project_development.py`) and extends the project API/service/UI. It does not add a second agent framework, SDK, queue, database model, external service, or arbitrary workspace access.

The provider is selected through the configured model allowlist and `complex` role. Each plan/source-group completion is a separate metered operation under a project-generation `UsageScope`; the application does not make live provider calls in tests. Errors are normalized at the API boundary without returning provider exception internals.

The existing project JSON metadata remains compatible: instructions default to an empty string when older metadata lacks the field. Project catalog/list responses intentionally omit instruction text; project detail/tree contains it only for the selected project.

## 2. Data flow and trust boundaries

1. The user selects an existing managed project (or creates one in Project Studio), writes requirements and optionally chooses context files. The UI discloses provider transmission before submission.
2. The API derives occupied file paths and sizes from the selected project's managed tree. It validates selected context membership, count and byte bounds before reading. ProjectService applies its UTF-8, symlink, file-type and secret screening.
3. The provider first proposes structured requirements analysis, a template, architecture, acceptance checklist and manifest. The model receives user text and project content only as untrusted data; its output cannot authorize writes.
4. Deterministic validation rejects unsupported paths/actions, unselected overwrites, duplicate/missing/extra generated paths, excessive sizes, incomplete README/dependency/environment requirements, malformed package JSON and screened secret/private-key content.
5. The provider returns full source in bounded groups. These bytes remain a response proposal; no file is written at generation time.
6. The user reviews the before/after text and explicitly submits the proposal to the separate apply route. Apply checks each current base digest (or nonexistence for a new path) and validates all changes before the first write.
7. The API/UI reports that code was not executed or verified. There is no command runner, environment setup, test runner or preview server.

## 3. Security, privacy and spend review

- Context is user-selected, project-scoped, max 24 files/12 KB each/48 KB total. Generated response groups are capped at four files and 64 KB; the file cap also follows project configuration.
- Project-relative path validation and the Phase 08 text suffix/symlink rules remain authoritative. A new `.example` suffix permits `documentation/environment.example`; only that exact filename receives the placeholder-aware environment validator.
- Source files with common credential assignments or private-key material are blocked before proposals are returned and again at apply. Environment files allow clear placeholder values on recognized sensitive variable names, not real credentials. These heuristics are not a complete secret detector.
- All inference continues through existing provider/model allowlist, capability, privacy, price, budget, output-limit and metering controls. The system does not bypass Phase 07's fail-closed cost policy.
- Approval is explicit in the UI and base-version checked, but the API has no authentication or signed proposal token. Treat it as same-device local API surface, not a remote authorization boundary. API callers must treat apply as explicit approval.
- Generated code remains untrusted and inert. Executing it in the JARVIS process/host is expressly prohibited; cloud isolation and preview-origin controls belong to a separately approved Phase 10.

## 4. Reliability and consistency

Planning/generation are request-bound rather than durable background tasks. A browser refresh discards the pending proposal; users can regenerate. This avoids introducing proposal persistence, encryption/deletion lifecycle or another migration in this phase.

Apply validates the full submitted change set and all base hashes first, then uses the existing per-file atomic replacement. A low-probability filesystem failure during a later replacement can leave earlier approved files written; the multi-file set is not transactionally atomic. Existing snapshots/restore provide a local recovery route, but the UI does not auto-create a snapshot before apply. This is documented as a known limitation rather than hidden as full transactionality.

The startup cleanup change ensures the SQLite engine is disposed if migration/catalog/recovery startup fails. Task runtime shutdown is skipped when database initialization did not finish and invoked after successful initialization, preventing a cleanup call against an unavailable schema.

## 5. Review findings and resolution

- **No unintended execution surface:** no code execution or dependency installation endpoint was added.
- **No unselected-file overwrite:** proposals cannot create over existing occupied paths; updates must originate in explicitly selected context. Apply rechecks exact base hashes.
- **No false verification claim:** API and UI statuses remain `not_executed`/`not_verified`, even after apply.
- **No privacy bypass:** project prompt, stored instructions and selected files travel through existing metered provider adapters; user disclosure was added.
- **Dependency and architecture scope:** no new production package, DB table or migration.
- **Known limitations:** live provider schema/output quality; client-only pending proposal; no live stage streaming; no multi-file transaction rollback; manual browser/device/accessibility testing; same-device unauthenticated API; plaintext local project data. These are listed in `PHASE_09_COMPLETION_REPORT.md` and `KNOWN_ISSUES.md`.

## 6. Validation reviewed

- Backend: 100 tests, Ruff check and format check passed.
- Frontend: 19 Vitest tests, TypeScript typecheck and Vite production build passed.
- `git diff --check` passed after final source/docs edits.
- Demo fixtures cover portfolio, task-manager, Python CLI and FastAPI file sets with representative implementation strings and dependency/README/environment checks. These tests do not execute the fixture code and do not substitute for live model output review.
- No live provider, paid request, browser automation against a real provider, or generated-code execution was performed.

## 7. Decision

The Phase 09 architecture is consistent with current project isolation, metered provider, explicit approval and no-host-execution boundaries. Accept the implementation locally with the limitations above. Stop at the phase boundary and wait for explicit approval before Phase 10.
