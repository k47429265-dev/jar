# Phase 11 completion report — Automatic Debugging and Validation

**Date:** 2026-12-20 UTC
**Branch:** `arena/fe383269-jar`
**Status:** Complete within local/fake-provider acceptance scope. Live model repair quality and cloud rechecks remain unverified.
**Previous phase:** Phase 10 reviewed and locally complete within its documented automated scope before Phase 11.
**Authorization boundary:** No new account/key, live model request, sandbox activation, paid operation, cloud recheck, or preview was used.

## Objective and master-spec requirements

Implement evidence-based repair attempts for managed projects: classify build/test errors, extract relevant evidence, select related files, create focused metered patch proposals, snapshot before apply, validate and apply only with approval, rerun actual checks through the isolated sandbox, detect unchanged/repeated failures, enforce configurable attempt limits, run regression tests when available, summarize failures and show unresolved issues. Do not modify unrelated working behavior or introduce unnecessary packages.

## Delivered

### Evidence and diagnosis

- Added `backend/app/project_debugging.py`: deterministic classes for missing dependencies, syntax/parse errors, test assertion failures, runtime type errors, build/compile errors, dependency installation failures and otherwise unclassified failures.
- Diagnostics are bounded, terminal escape codes are removed, common credential-like assignments and suspicious lines are redacted, and a normalized SHA-256 signature is created for repeated-failure comparison.
- The backend checks the execution belongs to the selected project and is a failed build/test run; it does not accept caller-supplied logs or arbitrary file paths.
- Related project files are ranked from explicit stack references and bounded path/name matches. At most eight small source/test files and 32,000 characters are sent as model context. Test source is read-only context; only selected existing `source/` files may be changed.

### Focused patch generation and validation

- Reuses the existing `ProviderRegistry` with `complex` role, structured tools and the existing privacy/capability/pricing/budget gates under `project_debugging` usage scope. No live provider was called.
- The strict repair tool enum permits only selected source paths; generated responses must include a concise diagnosis and one or more complete updated files. Paths, scope, unique files, UTF-8, secret screening, per-file configured size, aggregate 32 KB patch size, and actual content change are validated.
- Project content, tests and logs are explicitly treated as untrusted prompt data. There is no shell-command or arbitrary-code argument and no model output is executed on the JARVIS host.
- API proposal response returns the failure class/signature, diagnostic excerpt, related files, purpose and full before/after patch. Proposal does not modify project content.

### Safe apply, recovery, attempt management and validation

- Added `POST /projects/{project_id}/debug/apply` requiring explicit `approved: true`, matching proposal digest and matching base SHA-256 for every file. Only exact proposed source paths can be written.
- A snapshot is created before the repair write; snapshot ID is returned, shown in the UI and available for restore. Project history uses a separate private bounded file, excluded from normal project exports; it stores hashes, statuses, paths and snapshot/validation references, not raw logs or patch bodies.
- Added `JARVIS_DEBUG_MAX_ATTEMPTS` (default 3, valid 1–5) per identical failure signature; the backend rejects reuse of the same failed execution. Identical patch digests for the same failure are rejected, and the same normalized failure after apply is flagged as unchanged.
- Added `POST /projects/{project_id}/debug/validate` to record a new post-snapshot build/test execution for the same project/runtime and required operation. Test repairs require tests to pass; build repairs require build and, when a runnable test script/path is declared, a regression test run. Only completed `cleaned` results with exit code zero for all required operations can be marked `verified`.
- Remote validation remains a separate user-confirmed Phase 10 sandbox execution; the repair apply operation itself never executes generated code. Failure summaries, unchanged failures, required checks and unresolved statuses are shown in Project Studio.
- Repair history is capped at 256 attempts and 256 KB per project. No new database migration or runtime dependency was added.

### User experience

- Failed build/test UI exposes a clearly disclosed diagnosis/proposal step. Confirmation states that sanitized logs and relevant files are sent to the configured metered coding provider.
- Users review failure category/evidence, diagnosis and full source before/after patch, then separately confirm snapshot-backed apply and separately confirm remote validation execution.
- The UI shows snapshot recovery, remaining/required check statuses, repeated/unchanged failures and a final verified state only after recorded successful checks.
- The project repair history and snapshots are viewable after revisiting the project. Pending proposal patch bodies remain client-held and are not recoverable after browser refresh; server-side attempt metadata remains bounded.

## Validation evidence

- Backend: `.venv/bin/python -m pytest -q` — **119 passed**; `.venv/bin/ruff check app migrations tests` passed; `.venv/bin/ruff format --check app migrations tests` passed.
- Phase 11 contributes 11 backend test cases across `test_project_debugging.py` and `test_project_debugging_api.py`. They cover error classification/redaction, signatures, related-file selection, source-only patches, immutable tests, unsafe output, unchanged patches, explicit approval, project scoping, snapshot restore, duplicate patch/failed execution handling, configured attempt limits, unchanged failure detection and build/test verification requirements.
- Frontend: `npm test -- --reporter=dot` — **20 passed** in 7 files; `npm run typecheck` passed; `npm run build` passed. The Project Studio test exercises proposal review, snapshot-backed apply, separate remote approval and success reporting after validation.
- No new dependency or migration. Isolated SQLite `alembic upgrade head` and `alembic check` passed with “No new upgrade operations detected.” Tests use controlled/fake providers and fake execution records; these do not verify live model output, real sandbox builds/tests, provider billing, privacy terms or cloud cleanup.
- `git diff --check` passed after source and documentation edits.

## Acceptance assessment

| Master-spec acceptance | Result |
|---|---|
| Controlled example build errors can be corrected | A controlled fake-provider repair turns a source defect into a reviewed source-only patch, applies it after approval, preserves a pre-repair snapshot and records a successful post-repair validation. No live cloud repair was run. |
| System reruns actual checks after modifications | UI offers a separate explicit Phase 10 build/test sandbox operation and records its actual status/exit code; build repairs require applicable test regression runs. Execution is user-confirmed, not silently auto-launched. Real provider execution remains unverified. |
| Repair attempts stop at configured limits | Backend enforces `JARVIS_DEBUG_MAX_ATTEMPTS` (1–5, default 3) per signature, duplicate execution rejection and identical-patch rejection; tests cover the gates. |
| Previous project states are recoverable | Snapshot created before patch; API/UI surface snapshot ID and recovery; automated test restores baseline content. |
| Unrelated working features remain covered by tests | Full existing backend/frontend suites pass; no unrelated feature rewrite was made. |
| Failed tests are never presented as successful | Only successful completed checks with exit code zero count; a failing or unchanged signature remains visible and `verified` stays false. |
| The system does not silently remove failing tests | Repair enum and service enforce `source/` paths only; tests can be context but not patch targets. Test files stay unchanged. |

## Limitations and manual follow-up

- All model and sandbox behaviors are fake/local. Live repair output quality, provider schema compatibility, real build/test rerun behavior, network behavior, billing and service-side cleanup are unverified. No provider activation or paid operation is authorized by this implementation request.
- Secret detection/scrubbing is heuristic. Review diagnostics and selected files before sending project content to the configured model; do not include confidential project files.
- The source-only repair policy cannot repair test-only defects; users must fix test code manually or use the separate general development workflow.
- Pending generated patch text is client-held. A refresh can lose the proposal while its attempt metadata remains counted. The bounded history does not include an artifact purge UI and permanently rejects new attempts at its 256-entry cap.
- Each file write is atomic but a multi-file patch is not transactional. A partial filesystem write remains recoverable from the pre-repair snapshot; automatic rollback on write failure is not implemented.
- Execution records are in-memory per Phase 10; backend restart can make the source failed execution unavailable before proposing a repair.
- The local API has no authentication and must remain loopback-only. Explicit approval fields are local UI gates, not identity tokens.
- Manual target-browser/device, keyboard/focus, screen-reader, accessibility and visual QA remain outstanding.

## Final boundary

Phase 11 implementation and local automated validation are complete within the scope above. **Stop and wait for explicit approval before Phase 12 — Memory and Knowledge Base.** Live model/cloud operations and manual target-device QA remain unverified.
