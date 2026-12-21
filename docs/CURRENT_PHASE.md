# Current phase

**As of:** 2026-12-20 (UTC)
**Current phase:** Phase 07 — Cost Management and Multi-Model Routing
**Status:** Locally implemented and acceptance-validated. Production provider behavior and manual UI/accessibility review remain unverified. User review is requested before Phase 08.
**Next phase:** Phase 08 — not started; wait for explicit approval.

## Prior phase verification

Phase 06 is complete within its documented local boundary. Its durable SQLite task state, validated tool plans, bounded execution, pause/resume/cancel, persisted approval/input waits, recovery/reconciliation, inspector, and fake-provider/controlled-tool coverage are documented in `PHASE_06_COMPLETION_REPORT.md` and `PHASE_06_ARCHITECTURE_REVIEW.md`. Its prior validation passed (53 backend tests, 15 frontend tests, Ruff, migration check, typecheck, and production build). No live/paid provider call was used.

## Phase 07 delivered

- Provider/model registry with logical `simple`, `general`, `complex`, and `planning` roles; capability/privacy metadata; explicit overrides; deterministic complexity routing; optional paid-confirmed Gemini-compatible adapter alongside OpenAI.
- Effective-dated token prices, per-request price snapshots, conservative input/output reservations, provider-usage settlement clearly labeled as estimates, uncertain holds, serialized SQLite reservations, UTC daily/monthly/task limits, warnings, output/call caps, and fail-closed configuration/pricing/budget checks.
- Task/conversation usage association and opt-in fallback only for eligible pre-output transient failures with matching privacy classification. Provider keys and paid-service attestation remain backend-only.
- Usage/policy/catalog/pricing APIs and integrated usage dashboard. No new production dependency or orchestration framework.
- Corrected streamed Gemini tool-call validation so incomplete calls fail safely; malformed tool-call outcomes now retain an uncertain budget reservation instead of releasing it. Corrected model context metadata to match current official model cards while retaining JARVIS's smaller output cap. Renamed pricing-record timestamp metadata to `recorded_at` to avoid implying independent verification.

## Current-source verification (2026-12-20)

Checked official provider documentation directly:

- OpenAI's current model pages list `gpt-6-luna` and `gpt-6.1-terra` as available, with Responses streaming/function calling support, 1,050,000-token context windows, and standard short-context token prices of $0.10/$0.50 and $1.00/$5.00 per million input/output tokens respectively. Application output caps remain deliberately much lower.
- Google's Gemini 3.6 Flash model card lists the stable model, 1,048,576-token input context, function calling/structured outputs, and paid standard token prices of $0.75/$3.75 through 2026-12-31, changing to $1.50/$7.50 on 2027-01-01. Its OpenAI-compatibility documentation describes the Chat Completions endpoint, tools, streaming, and usage inclusion.
- The code's effective-dated prices and model-context metadata match those facts. This validates current public documentation only; it does not verify account access, live SDK behavior, entitlements, actual billing, privacy retention, or invoice reconciliation.

## Validation run

- Backend: Ruff lint passed; Ruff formatting check passed (37 files); **67 pytest tests passed**.
- Fresh isolated SQLite database: upgraded to Alembic head, **16 tables** present, Alembic check reported “No new upgrade operations detected.”
- Frontend: **16 Vitest tests passed** in 5 files; TypeScript typecheck and Vite production build passed.
- `git diff --check` passed after final edits.
- No live provider request, account/key access, or paid operation was performed. GitHub reported no PR status checks in the prior review; no CI pass is claimed.

## Remaining limitations

- Live OpenAI/Gemini authentication, tool-schema acceptance, response/usage normalization, account entitlements, outages/fallback, actual billing and invoice reconciliation remain unverified. No live request was authorized or made.
- The local ledger is not a provider/account hard cap; only requests through this SQLite install are included. Token estimates omit taxes, non-token charges, currency changes, and charges outside the app. Production budgets remain zero by default.
- Manual browser, accessibility, target-device and visual QA remains unrun. Automated component tests, typecheck and build do not replace those checks.
- Public model/pricing pages can change; these verified values are dated snapshots, not guarantees or quotes. User-entered rates are recorded, not independently verified.

**Phase boundary:** Phase 07 is complete within the implemented and locally verifiable scope; external provider behavior and manual UI validation are explicitly outstanding. Do not begin Phase 08 until the user reviews this report and explicitly approves proceeding.

See [`PHASE_07_ARCHITECTURE_REVIEW.md`](PHASE_07_ARCHITECTURE_REVIEW.md), [`PHASE_07_COMPLETION_REPORT.md`](PHASE_07_COMPLETION_REPORT.md), [`DECISIONS.md`](DECISIONS.md), [`ARCHITECTURE.md`](ARCHITECTURE.md), [`API_REFERENCE.md`](API_REFERENCE.md), [`SECURITY.md`](SECURITY.md), [`TESTING.md`](TESTING.md), [`PROGRESS.md`](PROGRESS.md), and [`ROADMAP.md`](ROADMAP.md).
