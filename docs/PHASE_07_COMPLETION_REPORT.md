# Phase 07 completion report — Cost Management and Multi-Model Routing

**As of:** 2026-12-20 (UTC)
**Branch:** `arena/fe383269-jar`
**Status:** Complete within the locally implemented and verifiable acceptance scope. Live provider behavior and manual UI/device/accessibility verification remain unverified; no live/paid requests were made.
**Next phase:** Phase 08 is not started. Wait for explicit user approval before beginning it.

## Prior-phase gate

Phase 06 was reviewed against the master specification and source/docs. Its durable task runtime, bounded plan/tool execution through existing registry/permission controls, task APIs/inspector, persisted waits, cancellation/recovery/reconciliation, and fake-provider/controlled-tool tests are present. Its validation passed with 53 backend tests, 15 frontend tests, Ruff, an isolated migration/Alembic check, frontend typecheck, and production build. Phase 06 is complete within its documented local boundary; no live provider call was used.

## Scope delivered

- Added a provider/model registry with stable `provider:model` IDs; `simple`, `general`, `complex`, and `planning` roles; capability, privacy, context and output metadata; deterministic complexity routing; and explicit user-selected model overrides.
- Preserved the OpenAI Responses adapter and added optional Gemini 3.6 Flash through Google's documented OpenAI-compatible Chat Completions endpoint using the existing OpenAI SDK (no new production dependency). Gemini requires backend key configuration and explicit paid-billing confirmation; unpaid Gemini is not exposed for task/chat content.
- Added effective-dated USD token pricing, versioned rate records, recorded timestamps/source URLs, per-request price snapshots, local request/usage ledger, task/conversation associations, and integer micro-dollar accounting.
- Added conservative bounded input/output cost estimates and pre-call SQLite reservations, serialized writer protection, UTC daily/monthly/per-task ceilings, warning thresholds, configurable output/model-call limits, settlement from provider-reported usage, and uncertain reservation retention. Production spend ceilings default to zero. Estimates are not invoices/provider hard caps.
- Added fail-closed handling for missing provider configuration, unknown prices and budget exhaustion; added optional fallback, disabled by default, permitted only for eligible pre-output transient errors and a configured target with matching privacy class, required role/capabilities, pricing and provider readiness.
- Added local usage dashboard/policy/model/pricing APIs and integrated Usage & budgets UI with budget controls, route configuration, privacy/configuration status, pricing editor/source, warnings, breakdown and recent records.
- Integration review strengthened malformed Gemini streamed tool-call rejection, retained uncertain reservations for malformed outputs, corrected official context metadata, and renamed the rate timestamp to `recorded_at` (not an assertion of independent verification).

## Current public-source verification (2026-12-20)

Official provider documentation was fetched and checked directly:

| Provider/model | Verified public details | Application data |
|---|---|---|
| OpenAI `gpt-6-luna` | Model page lists Responses, streaming and function calling; 1,050,000-token context; Standard short-context text pricing $0.10 input, $0.50 output, $0.01 cached input per million tokens. | Qualified ID and capabilities match; effective-dated rates match; application output cap remains 4,096 (policy can be lower). |
| OpenAI `gpt-6.1-terra` | Model page lists Responses, streaming and function calling; 1,050,000-token context; Standard short-context text pricing $1.00 input, $5.00 output, $0.05 cached input per million tokens. | Qualified ID and capabilities match; effective-dated rates match; application output cap remains 4,096. |
| Gemini 3.6 Flash | Google model card lists stable `gemini-3.6-flash`, 1,048,576 input-token limit, function calling/structured output; paid Standard $0.75 input / $3.75 output per million through 2026-12-31 and $1.50 / $7.50 from 2027-01-01. Google documents OpenAI-compatible Chat Completions, tools, streaming and usage inclusion. | Model/context metadata and both effective-dated price rows match. Application output cap remains 4,096. |

Sources: [OpenAI pricing](https://developers.openai.com/api/docs/pricing), [GPT-6 Luna model](https://developers.openai.com/api/docs/models/gpt-6-luna), [GPT-6.1 Terra model](https://developers.openai.com/api/docs/models/gpt-6.1-terra), [Gemini 3.6 Flash model/pricing](https://aistudio.google.com/docs/models/gemini-3.6-flash), [Gemini OpenAI compatibility](https://ai.google.dev/gemini-api/docs/openai), [Gemini API terms](https://ai.google.dev/gemini-api/terms).

Public docs can change. Verification is a dated point-in-time check, not a runtime auto-update, model account entitlement test, guarantee, or billing quote. No user/provider account was accessed.

## Acceptance status

| Requirement | Status | Evidence / boundary |
|---|---|---|
| Provider/model can change without rewriting the agent | Implemented and locally tested | Registry and provider-neutral chat/task seams; no live service verification |
| Economical/simple and complex routing | Implemented and tested | Deterministic roles, complexity rule and explicit override; route metadata exposed |
| Missing provider configuration handled | Implemented and tested | Safe readiness catalog and fail-closed provider gates |
| Known-cost requests respect local limits | Implemented and tested | Pre-call reservation, serialized concurrent reservations, exhaustion rejection and usage settlement |
| Usage associated with tasks/conversations | Implemented and tested | Usage rows include task/conversation and budget scope; task cost dashboard fields covered |
| Paid calls stop at local budget exhaustion | Implemented and tested | Zero-limit production default, positive-limit requirement and serialized reservation; not an account-wide/provider hard cap |
| Unapproved fallback denied | Implemented and tested | Default off; pre-output transient only; privacy, model, role/capability/configuration and pricing constraints |
| Unknown costs remain estimates / unknown price fails closed | Implemented and tested | Explicit estimate fields; no price means blocked; malformed model output retains uncertain reservation |
| Second provider and tool path | Implemented; fake SDK contract tested | Gemini completion/tool continuation, streamed deltas/tool assembly/usage, incomplete call rejection, and client close use a fake SDK client. Live provider schema/stream behavior remains unverified. |
| Usage dashboard | Integrated and automated-tested | Frontend 16 tests, typecheck and build; no manual browser/accessibility audit |
| Current public model/pricing metadata | Checked 2026-12-20 | Official pages and code metadata cross-checked; future provider changes remain possible |

## Validation run

- Backend (`backend/`): `.venv/bin/ruff check app migrations tests` passed; `.venv/bin/ruff format --check app migrations tests` passed (37 files); `.venv/bin/pytest -q` passed: **67 tests**.
- Isolated SQLite migration: upgrade to Alembic head passed; **16 tables** present; `alembic check` reported “No new upgrade operations detected.” No user database was modified.
- Frontend (`frontend/`): `npm test -- --reporter=dot` passed: **16 tests in 5 files**; `npm run typecheck` passed; `npm run build` passed.
- `git diff --check` passed after final source/doc edits.
- No account/key lookup, live API call, paid operation, or invoice reconciliation was performed. GitHub's prior PR check query returned no checks; no CI pass is claimed.

## Safety/configuration and remaining limits

- Put provider keys only in the backend environment. Gemini requires `GEMINI_API_KEY` plus `JARVIS_GEMINI_PAID_BILLING_CONFIRMED=true`; these values are never returned to the frontend.
- Production daily/monthly/per-task budgets seed at USD 0.00. The user must set positive local limits before a provider call can run. A local budget only covers this app/database, cannot enforce account-wide spend, and cannot guarantee a final provider invoice.
- Provider usage totals remain estimates. Taxes, currency conversion, provider/account fees, non-token charges, usage differences, other clients and some failures after sending cannot be reconciled here. An uncertain call retains its reservation pending explicit reconciliation.
- Live OpenAI/Gemini authentication, account entitlement, tool-schema acceptance, transport behavior, usage normalization, real outages/fallback, provider retention and actual billing remain unverified. No live request was authorized or made.
- The current official model/pricing facts are snapshots from 2026-12-20; recheck prior to paid use. Local user-edited pricing is recorded with source/time, not independently verified.
- Manual browser, target-device, accessibility/assistive-technology and visual QA remains outstanding; automated frontend tests/build do not establish it.

**Phase boundary:** Phase 07 local implementation/automated acceptance is complete. These externally unverifiable behaviors are not claimed as complete. Stop here and wait for the user's explicit approval before Phase 08.
