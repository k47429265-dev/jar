# Current phase

**As of:** 2026-12-20 (UTC)
**Current phase:** Phase 07 — Cost Management and Multi-Model Routing
**Status:** Implemented locally and automated-validated; **not yet declared complete** pending final integration review and current provider pricing/model verification.
**Next phase:** Phase 08 — not started; wait for explicit approval.

## Prior phase gate

Phase 06 is genuinely implemented and complete within its documented boundary. Its task state machine, durable SQLite state, validated task/tool plans, bounded execution, pause/resume/cancel, persisted approval/input waits, restart recovery, reconciliation, inspector and controlled-tool/fake-provider coverage are documented in `PHASE_06_COMPLETION_REPORT.md` and `PHASE_06_ARCHITECTURE_REVIEW.md`. Prior Phase 06 automated checks passed (53 backend tests, 15 frontend tests, Ruff, migration check, typecheck and production build). No live/paid provider call was used. Phase 07 work below builds on that existing implementation; Phase 08 has not been started.

## Phase 07 delivered so far

- Added a provider/model registry with logical roles (`simple`, `general`, `complex`, `planning`), capability and privacy metadata, explicit model overrides, deterministic complexity routing, and an optional paid Gemini-compatible adapter alongside OpenAI.
- Added effective-dated token-price records, immutable per-request price snapshots, conservative bounded request/output-cost reservations, settlement from provider-reported token usage labeled as an estimate, uncertain-outcome holds, UTC daily/monthly and per-task limits, warning thresholds, and bounded calls/output tokens.
- Added serialized SQLite reservations before paid provider calls, task/conversation associations, fail-closed behavior for absent configuration/prices/limits, provider/API-key privacy gates, and opt-in fallback that only retries pre-output transient failures when the fallback is configured, priced, capability/role eligible, and has the same privacy classification.
- Added `/api/v1/usage` dashboard, policy, model profile/catalog and effective-dated pricing APIs; the pricing editor only accepts provider documentation hosts. Price-entry timestamps are explicitly recorded, not represented as independently verified.
- Integrated the local usage/budget dashboard into the frontend, with budget and routing controls, model/privacy display, editable prices, recent ledger, warnings and spend breakdown. Chat/task creation is blocked while budgets are unconfigured; provider credentials remain backend-only.
- Added ADR-0015 and the Phase 07 architecture review. No production dependency or new orchestration framework was added; automated tests use fake credentials and do not contact providers.

## Verification performed for current Phase 07 work

- Backend: Ruff format check and lint passed; **62 pytest tests passed**.
- Migration: isolated temporary SQLite database upgraded to head; all **16** metadata tables were present and `alembic check` reported “No new upgrade operations detected.”
- Frontend: **16 Vitest tests passed** in 5 files; TypeScript typecheck passed; Vite production build passed.
- Coverage added for missing provider configuration, simple/complex auto routing, sequential and concurrent reservation/rejection/settlement, estimate labeling, allowed pre-output fallback and after-output/privacy mismatch denial, usage/model/policy APIs, pricing source host checks and zero-budget chat blocking.
- No live/paid provider calls or real account/key access were performed.

## Remaining acceptance and verification limits

- Review seeded model identifiers, capabilities and effective-dated rates against current official provider pages before enabling real usage. Provider prices, account entitlements and routing support are point-in-time facts; the current price source/user-entered values are not independently validated or a billing quote.
- Automated adapter coverage is still not equivalent to live provider compatibility, actual token billing, provider outages, regional entitlement, retention, or invoice reconciliation. Live testing requires explicit user authorization; none has been given or performed.
- The local ledger reports estimated USD from provider-reported token counts; it does not reconcile an invoice, taxes, non-token add-ons, account-level limits, or charges after the process loses connectivity. Unknown-cost models are blocked. An uncertain request retains its full reservation until manual reconciliation.
- No manual real-browser, accessibility, target-device, or visual QA was run. The dashboard compiles and passes component/app tests.
- SQLite budget writes are serialized locally; this is not a provider-side or cross-installation hard cap. Only one local application database is within the accounting boundary.

**Gate:** Phase 07 remains in progress pending final pricing/model verification and review of the remaining limits above. Do not begin Phase 08. Wait for user approval after reporting the Phase 07 state.

See [`PHASE_07_ARCHITECTURE_REVIEW.md`](PHASE_07_ARCHITECTURE_REVIEW.md), [`PHASE_07_COMPLETION_REPORT.md`](PHASE_07_COMPLETION_REPORT.md), [`DECISIONS.md`](DECISIONS.md), [`ARCHITECTURE.md`](ARCHITECTURE.md), [`API_REFERENCE.md`](API_REFERENCE.md), [`SECURITY.md`](SECURITY.md), [`TESTING.md`](TESTING.md), [`PROGRESS.md`](PROGRESS.md), and [`ROADMAP.md`](ROADMAP.md).
