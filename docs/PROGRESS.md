# Development progress

**Last updated:** 2026-12-20 (UTC)
**Branch:** `arena/fe383269-jar`
**Current phase:** Phase 07 — Cost Management and Multi-Model Routing. Implemented and locally automated-validated; final phase gate remains open. Phase 08 has not started.

## Prior phase verification

Phase 06 — Agent Runtime and Task Planning — was reviewed against the master requirements and is complete within its documented boundary. Its finite task runtime, persisted task state, bounded approved-tool execution, task APIs/inspector, restart recovery and reconciliation have local fake-provider/controlled-tool coverage. The prior full validation was 53 backend tests, 15 frontend tests, Ruff, isolated migration/Alembic check, TypeScript and production build. Live provider use remains unverified. See `PHASE_06_COMPLETION_REPORT.md`.

## Phase 07 — Cost Management and Multi-Model Routing

### Implemented

- Provider-neutral registry, allowlisted qualified model IDs, logical `simple`, `general`, `complex`, `planning` roles, capability/privacy metadata, complexity-aware deterministic `auto` routing and user model overrides.
- Optional Gemini OpenAI-compatible adapter beside existing OpenAI Responses adapter; paid Gemini key and explicit paid-billing confirmation are required. Provider keys stay in backend config.
- Effective-dated USD token price records and per-request price snapshots. Known-cost calls require an active supported price; source URL hosts are restricted to provider documentation hosts. User-entered prices are timestamped as recorded, not independently verified.
- Integer micro-dollar budget ledger, serialized pre-request reservations, conservative input/output estimate, provider-token settlement, pending/uncertain reservations, UTC daily/monthly/per-task limits, warning thresholds and maximum output/model-call limits.
- Task/conversation usage associations. Paid task creation and chat fail closed when provider or positive limits are missing. Fallback is off by default and may only occur before output on transient failures when configured and when price, role/capabilities, configuration and privacy classification match.
- `/api/v1/usage` dashboard, policy, catalog/profile and effective-dated pricing endpoints. Integrated responsive usage UI includes budget/routing controls, provider configuration/privacy status, cost breakdown and recent ledger.
- ADR-0015 plus `PHASE_07_ARCHITECTURE_REVIEW.md`, this phase gate, and a detailed `PHASE_07_COMPLETION_REPORT.md`.

### Automated validation run

- Backend from `backend/`: Ruff format check passed, Ruff lint passed, **62 pytest tests passed**.
- Fresh isolated SQLite migration to Alembic head passed; metadata matched all **16** tables; `alembic check`: “No new upgrade operations detected.”
- Frontend from `frontend/`: **16 Vitest tests passed** in 5 files; TypeScript typecheck passed; Vite production build passed.
- No new production dependency was added; all provider tests use fake credentials/controlled clients and no network or paid call.

### Still open / limits

- Recheck current model identifiers/capabilities and the seeded official prices against their provider documentation before real use; provider pages and prices change. No model-price values are a guarantee of account eligibility or final billing.
- No live OpenAI/Gemini schema compatibility, account entitlement, network failure, provider-reported usage, invoice reconciliation, retention behavior, taxes, or non-token charges were tested. No live/paid call was made.
- The usage ledger is local to this SQLite install. It cannot impose provider-side/account-wide caps and estimates do not guarantee a final charge; unknown-cost models are blocked and ambiguous calls keep their reservations.
- Manual browser/accessibility/device validation remains unrun. Local frontend tests, typecheck and build pass.
- Phase 07 is therefore **in progress pending final current-price/model verification and final integration review**. Do not begin Phase 08; wait for user approval.

## Phase ledger

| Phase | Name | Status |
|---:|---|---|
| 00 | Research and Technical Validation | Complete; current provider facts may change |
| 01 | Foundation and Repository Setup | Complete on documented runner |
| 02 | Database and Persistence | Complete on documented runner |
| 03 | AI Provider and Chat Engine | Implemented/fake-provider validated; live behavior unverified |
| 04 | User Interface and Design System | Implemented; manual device/accessibility review outstanding |
| 05 | Typed Tools, Permissions and Approvals | Implemented; automated checks pass |
| 06 | Agent Runtime and Task Planning | Complete locally; see Phase 06 report; live provider/manual UI behavior unverified |
| 07 | Cost Management and Multi-Model Routing | Implemented and automated-validated; final gate open |
| 08–20 | Per master specification | Not started; Phase 08 awaits approval |

For runner and security context, see `TESTING.md`, `SECURITY.md`, `TECH_RESEARCH.md`, `DECISIONS.md`, `CURRENT_PHASE.md`, and the phase completion/review records.
