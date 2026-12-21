# Phase 06 architecture review — Agent Runtime and Task Planning

**Reviewed:** 2026-12-20 UTC  
**Prerequisite:** Phase 05 PR #5 is merged; current branch is fast-forwarded to merge commit `b84179f`.  
**Implementation status at review:** No Phase 06 source changes had been made.

## Specification checked

Read the complete extracted master specification (`JARVIS_Master_Architecture_and_Development_Plan.docx`; 3,008 extracted lines / 106K characters), the exact Phase 06 section (section 7, lines 1924–1954), Phase 05 completion report, `AGENTS.md`, README, current phase/progress/roadmap, architecture, technology stack/research, decisions, known issues, API/security/testing documentation, provider and tool code, persistence models/migrations/repositories/services, chat routes, frontend API/workspace, and existing tests.

Phase 06 requires async Python execution, Pydantic, SQLite-backed durable task/run state, explicit finite transitions, a bounded single-agent loop, complex-request plans with dependent steps, progress events, pause/cancel, approval/input waits, retry and repetition bounds, checkpoints and restart recovery, a task inspector, current/completed operation display, and verified final results. Phase 07 cost accounting/routing, Phase 08 project CRUD, and any later-phase capability remain out of scope.

## Existing boundaries confirmed

- Phase 05 is merged and provides strict Pydantic tool definitions, canonical action hashes, deterministic permission checks, expiring one-use approval grants, execution timeouts, result validation, and sanitized tool audit rows. All task-originated operations must continue through this exact registry/policy/approval/dispatch boundary.
- The existing provider contract and OpenAI Responses adapter support normalized async streaming and structured function calls. A deterministic fake provider is already used for offline integration tests. The live provider/key path remains unverified and will not be used.
- SQLAlchemy/pysqlite is intentionally synchronous and SQLite is a single local database; Alembic is the only schema authority. Conversation persistence uses per-request sessions and transactional services.
- Phase 05 chat approvals are bound to a tool and validated-argument digest, but their current approval records have no task/step relationship. Its chat route waits inside one SSE request and is not a durable task executor.
- The React workspace has streaming/activity and approval display but no durable task API, event history, task inspector, or restart recovery UI.
- ADR-0006 already selects a custom bounded single-agent state machine, explicitly rejecting a new orchestration framework.

## Conflicts and resolutions before implementation

1. **Async runtime vs synchronous SQLite session boundary.** Phase 06 names async Python execution, while ADR-0004 and the working application use synchronous SQLAlchemy/pysqlite. Keep the async task/provider loop and retain SQLite/Alembic/synchronous persistence; perform only short bounded DB transactions between awaits with a fresh session per operation. Do not introduce `aiosqlite`, a queue service, or a database migration framework change.
2. **Ephemeral chat approval vs durable task wait.** The Phase 05 chat approval flow cannot be used as task execution state: it is tied to an HTTP stream and lacks task/step correlation. Persist task state as `waiting_for_approval`, retain the existing exact-action approval grant and approval endpoint semantics, associate the pending approval with the task step in Phase 06-owned metadata, and resume only after revalidating/consuming that exact grant. A restart must preserve the wait; never infer approval from model output or UI state.
3. **Provider tool proposals vs task execution.** Models and plans are untrusted. Plans may reference only registry-discovered tool IDs and validated, typed arguments; dependency references must be acyclic and bounded. Every proposed operation is re-prepared and re-authorized immediately before dispatch. No shell, arbitrary Python, network tool, project catalog, or fabricated workspace capability is added.
4. **Ambiguous side effects vs retries/recovery.** Existing tool timeout results do not guarantee that a synchronous operation did not finish after the timeout. Record an execution intent/checkpoint before dispatch. Read-only failures can retry within a small fixed limit; repeated identical action hashes stop. For any non-read-only operation with an uncertain outcome, stop in `reconciliation_required`; do not automatically retry. The user must inspect/verify its effect or explicitly resolve the checkpoint before continuation.
5. **Unspecified planning/verification protocol vs provider-specific adapter.** Keep the state machine provider-neutral and custom. Define narrow injected planner/verifier contracts for tests; production may use the existing configured provider adapter with bounded structured outputs. Verification is evidence-based (completed tool outcome/result), not model self-attestation. A model may draft a user-facing summary, but the completion summary is constrained to persisted verified steps.
6. **Phase boundary.** Add only task/run/step/event state, runtime/API/UI, tests and documentation for Phase 06. Do not add budgets, cost ledgers, model routing, project workspaces, memory, external integrations, generated code, or any Phase 07+ feature.

These resolutions preserve the existing technology and security decisions. No new production dependency or framework is justified.

## Focused implementation plan

1. Add SQLite models/migration and strict Pydantic task contracts for task, agent run, dependent steps, execution checkpoints, progress events, and durable approval/input waits.
2. Implement deterministic state transitions, bounded planning and execution, cancellation/pause checks, fixed retries and repeated-action guards, checkpoint recovery, approval/input resume, and evidence-based completion.
3. Add local task APIs and progress-event access, reusing Phase 05 registry and approval services; preserve existing chat behavior.
4. Add a React task inspector with current operation, completed steps, visible errors, approval/input controls, pause/resume/cancel, and persisted task history.
5. Add isolated fake-provider/controlled-tool tests for success, limits, waits, cancellation, restart recovery, ambiguous operations, history, and verified summaries; run applicable regression, migration, lint, frontend/type/build checks.
6. Update phase documentation and provide the required completion report; stop before Phase 07.
