# Phase 11 architecture review — Automatic Debugging and Validation

**Date:** 2026-12-20 UTC
**Branch:** `arena/fe383269-jar`
**Decision:** Accept for documented local/fake-provider acceptance. Live model generation and cloud revalidation remain unverified. No paid request or provider activation occurred.

## Previous-phase verification

Phase 10 was reviewed before proceeding against its completion report, source, configuration gates and tests. The E2B integration remains disabled by default; prior local acceptance uses a fake sandbox. For this Phase 11 turn, the complete backend regression suite (119 tests) and frontend suite (20 tests), typecheck/build and Ruff checks passed, including Phase 10 tests. This confirms local regression compatibility, not live cloud acceptance. Cloud/account/billing/preview behavior remains separately gated and no key/account/live execution was used.

## Master-spec alignment

The master specification's Phase 11 objective is evidence-based correction of application errors. It calls for error classification/extraction, related files, focused prompts, targeted patches, snapshots, validation/apply, real reruns, unchanged-failure and repeated-attempt detection, configurable limits, regression checks, failure summaries and explicit unresolved status. The implementation reuses the existing metered provider and isolated Phase 10 execution boundaries rather than adding a parallel agent/runtime.

## Data flow and state transitions

1. The user starts a debug proposal only from a failed `build` or `test` execution belonging to the selected managed project. Preview, caller-provided diagnostics, arbitrary paths and unknown project/execution relationships are rejected.
2. Deterministic code strips terminal escapes, caps diagnostics, masks common credential-like lines, classifies the failure and creates a normalized SHA-256 fingerprint. It ranks relevant `source/` and `tests/` paths from explicit stack references and bounded filename matches; only a small capped subset is read.
3. The repair prompt sends scrubbed failure evidence and selected project text through the existing metered `ProviderRegistry`, role `complex`, structured-tool requirement, privacy/capability/pricing and budget checks. Inputs are explicitly described as untrusted data. The strict tool schema only permits selected source file names.
4. Generated files are validated for exact selected path, source-only scope, UTF-8, credential screening, size and changed content. No file write or code execution occurs at proposal time. The client shows diagnosis, sanitized evidence and full before/after source contents.
5. Apply requires explicit approval. It validates the attempt, exact canonical patch digest, allowed paths and current SHA-256 base content, creates a project snapshot first, then writes only the approved source paths. The API does not invoke a compiler or test process.
6. The UI requires a separate Phase 10 remote build/test approval. Validation records only a new execution for the same project/runtime and an expected operation, started after the snapshot. A build repair also requires a test run when the project exposes a runnable test path/script. Test repairs require test reruns. `verified` is set only after every required operation has `cleaned` status and exit code zero; failures stay visible.
7. Repair history stores bounded attempt identifiers, class/signature, status, changed paths, snapshot ID and validation results. Raw logs, full patches, project context and credentials are not stored in repair history. History is excluded from normal project ZIP export.

## Limits and safety review

- Default attempt cap is three per identical fingerprint, configurable with `JARVIS_DEBUG_MAX_ATTEMPTS` to 1–5. A failed execution ID cannot be reused. Identical patch digests for the same failure are rejected. Validation fingerprints expose an unchanged failure after an applied patch.
- Project history is serialized by an in-process lock, bounded to 256 attempts and 256 KB. The local API is single-process/loopback-only and unauthenticated; this lock is not a cross-process/distributed coordination primitive.
- Patches may only modify existing `source/` paths. Test files are read-only context, preventing repair from deleting assertions or masking failed tests through this workflow. This intentionally cannot fix test-only defects.
- Snapshots preserve the prior eligible project files and UI exposes a restore action. Each per-file write is atomic, but a multi-file patch is not a filesystem transaction. If a later write fails, the pre-repair snapshot remains the recovery path; rollback is not automatic.
- Logs and source are untrusted. Common credential-like content is scrubbed/screened, but the filter is heuristic and does not guarantee secret removal. The UI discloses transmission to the configured metered model provider; users should review selected project contents and provider privacy terms.
- Provider repair proposals remain client-held until apply. A browser refresh can lose a pending proposal, while its server-side attempt counter remains reserved. It cannot be silently replayed or retrieved after refresh; a subsequent failed execution can consume another bounded attempt.
- Backend API callers can submit `approved: true`, as with existing same-device APIs; this is not authenticated user identity or a signed approval token. Keep backend loopback-only.
- Execution status is in-memory per Phase 10. A backend restart can make the failed execution unavailable before a repair is proposed. Durable execution queues and proposal persistence were not added.

## Validation reviewed

- Backend full suite: **119 passed**; Ruff check and format passed. New tests cover classification/redaction, source/test ranking, strict patch schema, test immutability, SHA-256 review/apply, snapshot restoration, attempt cap, repeated patch, unchanged failure, project scope, and post-repair build/test verification state.
- Frontend: **20 Vitest tests**; typecheck and production build passed. The UI test covers the confirmation boundaries and only reports repair verification after an explicitly recorded successful check.
- Existing Phase 10 fake-provider tests remain included in the backend suite. No provider call, cloud sandbox, billable request or preview URL was used.
- No new dependency or migration.

## Decision

The implementation conforms to the modular-monolith, metered-provider, proposal-first, explicit-approval, isolated-execution and no-host-execution boundaries. Phase 11 is locally accepted within the documented limitations. **Stop and wait for explicit approval before Phase 12.**
