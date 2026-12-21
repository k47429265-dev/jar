# Phase 07 implementation and validation report

**As of:** 2026-12-20 (UTC)
**Phase:** Cost Management and Multi-Model Routing
**Status:** Implemented and automated-validated locally; final acceptance gate remains open. Phase 08 has not started.
**Scope:** Phase 07 only. No live/paid provider requests, real credentials, or new production dependencies were used.

## Prior-phase verification

Phase 06 was reviewed against the master specification and current source/docs. Its durable task runtime, bounded plan/tool execution through the existing registry and permission controls, task APIs/inspector, persisted waits, cancellation/recovery/reconciliation, and fake-provider/controlled-tool tests are present. Prior independent checks passed with 53 backend tests, 15 frontend tests, Ruff, fresh Phase 06 migration/Alembic check, frontend typecheck and production build. Phase 06 is complete within its documented local boundary; live provider behavior and manual device/accessibility checks remain unverified.

## Phase 07 implementation

- **Provider registry and roles:** stable `provider:model` IDs, allowlisted profiles, `simple`, `general`, `complex` and `planning` roles, capability/privacy metadata, explicit user-selected model overrides and deterministic complexity routing. Unknown, disabled, unconfigured, unpriced and capability-ineligible choices fail closed.
- **Optional second provider:** added Gemini through its documented OpenAI-compatible interface with the existing OpenAI SDK. Gemini is selectable only when a backend key and paid-billing confirmation are configured. Existing OpenAI Responses integration remains behind a provider-neutral registry. No provider credentials go to the browser.
- **Pricing and accounting:** seeded effective-dated USD token rates, price snapshots per request, estimates from bounded UTF-8 request size plus capped output, token-based settlement, and local usage records with provider/model/operation/task/conversation association. Unknown prices are blocked. Entries show recorded time and source, not a claim of independent verification.
- **Budgets/reservations:** integer micro-dollar accounting, serialized SQLite reservations before provider calls, UTC daily/monthly/per-task ceilings, warning thresholds, output-token and per-task model-call caps. Production limits default to zero; chat/task operations cannot initiate paid model calls until positive daily/monthly/task values are explicitly saved. Pending/uncertain calls hold their reservation. Failures remain estimates, not invoice totals.
- **Routing/fallback:** role route maps and `auto` complexity thresholds are configurable locally. Fallback is disabled by default; if enabled, it only applies to a pre-output transient provider outage and only when the configured target resolves, is priced/eligible and uses the same privacy classification. There is no fallback after a text delta.
- **Usage API and UI:** implemented `/api/v1/usage/dashboard`, `/policy` GET/PATCH, `/models` catalog and model profile PATCH, `/pricing` read and per-model effective-dated PUT. Provider documentation source hosts are checked. Integrated a Usage & budgets navigation section with policy, routing, privacy/configuration status, price editing, cost breakdown, warnings and recent request ledger.
- **Tests and architecture records:** added focused cost/API/fallback tests, including concurrent reservation serialization, simple/complex routing, and fallback allowed only before output, plus frontend integration/fail-closed checks. Architecture decisions are in ADR-0015; implementation rationale/risks are in `PHASE_07_ARCHITECTURE_REVIEW.md`.

## Acceptance status

| Requirement | Status | Evidence / limitation |
|---|---|---|
| Provider can change without rewriting agent | Implemented locally | Registry and adapter factory retain provider-neutral chat/task seams; no live adapter validation |
| Economical routing for simple requests | Implemented locally | Deterministic role routing and explicit override; saved defaults route simple work to the economical profile |
| Missing provider config handled | Implemented and tested | Config/catalog endpoint reports readiness; runtime fails closed; fake credentials only |
| Known-cost requests obey local budget | Implemented and tested | Pre-call reservation; boundary rejection and settlement covered; not a provider/account hard cap |
| Usage linked to tasks | Implemented locally | Usage rows carry task/conversation IDs and dashboard summarizes task/scope; no live task provider call |
| Paid requests stop at budget exhaustion | Implemented locally | Zero-limit default and reservation checks; concurrency relies on the single local SQLite database |
| Unauthorized fallback blocked | Implemented and tested with controlled providers | Disabled by default, allowed pre-output transient fallback, after-output fallback denial, role/capability/price/config checks, and privacy-class mismatch rejection are covered; live provider behavior remains unverified |
| Unknown charges labeled estimates | Implemented locally | Provider-reported token use is still marked estimated; absent price blocks; non-token/account charges are not reconciled |
| Usage dashboard | Integrated locally | App section + API; 16 frontend tests, typecheck and build pass; no manual browser/accessibility QA |
| Current model/pricing facts | **Not finally verified** | Seed values came from official sources checked 2026-12-20 but are time-sensitive; recheck before real use |

## Validation actually run

- Backend (`backend/`): `.venv/bin/ruff format --check app migrations tests` and `.venv/bin/ruff check app migrations tests` passed; `.venv/bin/pytest -q` passed: **62 passed**.
- Fresh migration: a disposable SQLite file upgraded to Alembic head; all **16** ORM tables were present; `alembic check` reported “No new upgrade operations detected.”
- Frontend (`frontend/`): `npm test -- --reporter=dot` passed **16 tests in 5 files**; `npm run typecheck` passed; `npm run build` passed.
- No provider HTTP requests or paid operations were made.

## Configuration and usage notes

- Set provider credentials only in the backend environment. OpenAI requires `OPENAI_API_KEY`; Gemini requires `GEMINI_API_KEY` and `JARVIS_GEMINI_PAID_BILLING_CONFIRMED=true` for paid-service attestation. Neither key nor the confirmation secret is returned by an API.
- Production spend limits are zero by default. Configure positive daily, monthly and task limits in Usage & budgets before a provider request can run. Choose values deliberately; test-environment seeded limits exist only for tests.
- Current seeded rates/profile metadata are point-in-time and should be checked against the linked official sources. Local price edits must use provider documentation hosts but are not independently checked for accuracy or terms. They are not a quote.
- The Gemini unpaid service must not receive task/chat content because provider terms allow content use for product improvement/human review. Paid Gemini terms still have limited safety/security logging. OpenAI retention/abuse-monitoring caveats also apply.

## Remaining limits / gate

1. Verify model IDs, role capabilities and effective prices against current official provider docs before real provider use; no live test was authorized.
2. Live schema acceptance, account entitlement, actual provider usage normalization, outage/fallback behavior, billing and invoice reconciliation are unverified. There is no live provider integration test in this report.
3. Local budgets protect only requests made through this one SQLite install; they cannot guarantee the provider's final bill, charges after process loss, non-token costs, taxes, or other clients/account use. Recommend provider-side caps independently.
4. An interrupted call without trustworthy usage retains its estimated reservation until the user's state is reconciled. No automated billing reconciliation or remote ledger exists.
5. Manual browser, accessibility and target-device checks are outstanding. Automated UI/build checks are not a substitute.

Phase 07 remains in progress until current catalog/pricing facts and remaining integrations are reviewed. Stop here; do not start Phase 08. Wait for explicit user approval before moving on.
