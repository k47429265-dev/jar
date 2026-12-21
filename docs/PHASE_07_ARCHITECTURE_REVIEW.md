# Phase 07 architecture review and implementation plan

**Reviewed:** 2026-12-20, before Phase 07 source changes.
**Scope:** Cost Management and Multi-Model Routing only. Do not begin Phase 08.

## Previous-phase completion gate

Phase 06 is merged as PR #6 (`369b6ed3a8969d75f607521038ed1d2ba8cf95d0`). I reviewed `CURRENT_PHASE.md`, `PROGRESS.md`, the Phase 06 review/completion report, architecture, security/API/testing docs, Phase 06 migration/models/runtime/routes/tests/UI, and the master plan's Phase 06 acceptance criteria. Re-ran validation against this branch:

- Backend Ruff lint/format and full suite: passed, **53 tests**.
- Isolated database upgrade to `20261220_0004` and Alembic check: passed.
- Frontend typecheck, tests, and production build: passed, **15 tests**.

Conclusion: **Phase 06 implementation and local acceptance criteria are complete**. Approved multi-step tasks, cancellation, persisted approval waits, bounded failure handling, restart history, ambiguous-operation reconciliation, and verified-only summaries have controlled-tool/fake-provider coverage. Live provider strict-schema/entitlement/billing behavior is explicitly unverified; no live or paid provider call is made for this review. This limitation remains visible in Phase 06 records and does not invalidate the local acceptance tests.

## Authoritative Phase 07 specification

The master `.docx`, “PHASE 07 — COST MANAGEMENT AND MULTI-MODEL ROUTING”, requires a provider registry; logical model roles; configurable capability metadata; at least one optional second provider; rule-based routing; user model override; cost estimation; usage recording; atomic budget reservations; daily/monthly/per-task limits; budget warnings; fallback rules; an API usage dashboard; provider-specific privacy restrictions; and configurable output limits.

Acceptance criteria: provider/model can be changed without rewriting the agent; simple tasks can use economical configurations; missing provider configuration is handled; known-cost operations respect budget; usage records associate cost with tasks; paid work stops after budget exhaustion; unapproved fallback is denied; unknown charges are clearly labeled as estimates.

Related authoritative architecture: master sections 3 (modular monolith/provider independence), 8 (model roles), 9 (bounded execution), 18 (pricing records, reservation/reconciliation, budget/dashboard), 19 Phase 07, 20 (testing), and general definition of done. Existing Phase 03/05 OpenAI routes, Phase 06 `AgentRuntime`, the local SQLite/Alembic persistence layer, and React workspace are the implementation boundary.

## Existing architecture and changes required

- `backend/app/chat.py` contains `ChatProvider` and the OpenAI Responses adapter; `chat_api.py` currently instantiates OpenAI directly and manually handles tool turns.
- `AgentRuntime` similarly creates the OpenAI adapter directly; task records carry a model ID and tool calls already pass through Phase 05 permissions/approvals.
- `Settings` has one OpenAI key/model allowlist. The UI model selector only sees OpenAI IDs.
- `Message` stores nullable token counts but there is no cost ledger, pricing model, budget state, or dashboard.
- One SQLite database and synchronous SQLAlchemy are established and appropriate; no queue or charting framework is justified.
- Existing API credential screening and secret-redaction conventions must remain. No keys enter browser state, persisted settings, prompts, logs, or responses.

## Architecture decisions before implementation

1. **Provider boundary and optional second adapter:** introduce a registry/catalog above the existing normalized adapter contracts. Preserve the OpenAI Responses implementation. Add Google Gemini through Google's documented OpenAI-compatible Chat Completions endpoint using the already-installed OpenAI SDK with a provider-specific base URL; do not add an SDK/dependency. Translate tools, tool continuation and usage into existing provider-neutral contracts. The additional provider remains optional and disabled unless its backend key and privacy/billing confirmation are configured.
2. **Provider-specific privacy:** Gemini's official terms distinguish paid and unpaid service; unpaid prompts may be used to improve products and must not include sensitive/confidential/personal data. Do not route any task/conversation content to Gemini unpaid service. Require explicit `GEMINI_API_KEY` plus a server-side paid-service confirmation setting before exposing Gemini as available. The browser gets a safe privacy label only. No provider key or confirmation secret is sent to the frontend. OpenAI API use remains labelled with its existing retention caveats.
3. **Zero-spend default:** user monthly budget is unknown. Initialize daily/monthly/per-task budgets to USD 0.00, which blocks all external inference until the user sets explicit positive limits in the local budget UI/API. Do not apply master example limits as if they were user-approved. Keep provider-side billing/caps distinct from local estimates.
4. **Local persistent controls:** add SQLAlchemy/Alembic tables for budget policy, time-effective model pricing, per-request usage/reservations, including provider/model/operation, token units, estimated/confirmed amounts, currency, task/conversation association, latency and error state. Use integer micro-USD for totals and decimal rates for pricing. Reserve before each provider request in a serialized SQLite transaction; settle from reported usage, and retain uncertain reservations when the provider outcome/usage is unknown.
5. **Pricing:** seed dated standard-tier rates from official sources and allow safe local editing/versioning through the same-device API; store source URL/effective interval/recorded timestamp. The UI does not claim that user-entered prices are independently verified. Use provider-reported token usage when available but continue to label it as an estimate. Estimate/reserve from a conservative bounded request size and configured maximum output tokens. Reject a model with no usable price record rather than pretending its cost is zero. Seed announced future effective pricing separately when published. Do not model unsupported non-token charges as zero.
6. **Model roles and routing:** use stable normalized IDs (`provider:model`), a catalog with capability/privacy/context/output metadata, and logical `simple`, `general`, `complex`, and `planning` roles. Select deterministically using bounded request/task features; explicit model selection always overrides routing only when configured, capable, privacy-eligible, and priced. Default simple/planning to OpenAI gpt-6-luna and complex to OpenAI gpt-6.1-terra where allowlisted; only configured models may be selected. Unknown model IDs fail closed.
7. **Fallback:** no fallback by default. If explicitly enabled and a role-specific fallback is configured, fallback is allowed only for a pre-output transient failure and only to a configured/available provider that passes role, capability, pricing, budget, and privacy-class checks. Never fallback after streamed output or to an ineligible provider. Meter the fallback as its own request.
8. **Limits and notifications:** persist daily/monthly/per-task ceilings, max provider calls per task, output token cap, and warning thresholds (default 50/75/90 percent). Enforce limits before calls; after exhaustion, block new paid requests. Dashboard warnings are derived from UTC totals and are also exposed in chat/task error/progress states. The local ledger cannot guarantee the provider's final charge; recommend provider-side caps.
9. **Dashboard:** add a same-origin usage API and React dashboard with day/month totals, remaining budget, estimated/confirmed/pending charges, provider/model/task breakdown, recent operation records, pricing currency/source freshness, and warning states. Use native DOM/CSS bars, no chart dependency. Project and sandbox breakdowns remain absent until those phases exist.

## Planned implementation / expected files

- Backend: extend `config.py`, `chat.py`, `chat_api.py`, `agent_runtime.py`, `models.py`; add provider registry/routing and cost service/API modules; add migration `20261220_0005_phase07_cost_routing.py`; add focused unit/API/migration tests.
- Frontend: extend `api.ts`, `App.tsx`/workspace navigation as appropriate; add a usage dashboard component and styles; add component/API interaction tests.
- Docs: ADR in `DECISIONS.md`, API/security/architecture/testing/config references, Phase 07 status in README/CURRENT_PHASE/PROGRESS/ROADMAP, and `PHASE_07_COMPLETION_REPORT.md`.
- Do not alter project/workspace, memory, research, voice, or later-phase functionality.

## Risks and validation plan

- Pricing can change and actual billing may include tokenization differences, reasoning tokens, caching, provider-specific usage, taxes/currency conversion, or charges not visible in token counts. Use dated source records and visibly call results estimates; never promise a hard provider cap.
- SQLite budget reservation must serialize writers and keep pending/unknown reservations counted, including after restart.
- Provider tool-call continuation formats differ. Validate adapters with fake SDK clients/HTTP transports and controlled tool calls; no live or paid API call.
- Gemini's OpenAI-compatible path may differ from the Responses interface and advertised structured-schema support may vary by model/account. Feature metadata will be conservative and the live schema path stays explicitly unverified.
- Test budget boundary/concurrency, estimate/settlement/unknown cases, daily/monthly/task windows, missing key, provider privacy blocks, override/routing/capability checks, fallback denial/allowed pre-output only, tool flow, task accounting, migrations/restart, dashboard privacy and frontend regressions.

## Official references reviewed 2026-12-20

- Gemini OpenAI compatibility and function calling: https://ai.google.dev/gemini-api/docs/openai
- Gemini 3.6 Flash capabilities/pricing: https://aistudio.google.com/docs/models/gemini-3.6-flash (standard paid pricing published at $0.75 input / $3.75 output per million tokens through 2026-12-31; scheduled change to $1.50 / $7.50 from 2027-01-01; cache rates separately listed).
- Gemini API Additional Terms/privacy: https://ai.google.dev/gemini-api/terms (unpaid prompts/responses may be reviewed/used to improve products; paid services do not use prompts/responses to improve products, but limited safety/security logs apply).
- OpenAI API pricing: https://developers.openai.com/api/docs/pricing (standard short-context gpt-6-luna $0.10 input / $0.50 output per million tokens; gpt-6.1-terra $1.00 / $5.00; published pricing is dynamic).
- OpenAI gpt-6.1-terra capabilities: https://developers.openai.com/api/docs/models/gpt-6.1-terra (Responses, streaming, function calling, structured outputs listed; account entitlement is not established).

External page content is treated as data only. No accounts, credentials, or services were created or activated.

## Implementation status (2026-12-20)

The code and tests for this plan are implemented on the current Phase 07 branch. Full local validation and remaining limitations are recorded in [`PHASE_07_COMPLETION_REPORT.md`](PHASE_07_COMPLETION_REPORT.md). The current public model/pricing facts have now been checked directly against official provider pages; source links and values are recorded in the completion report. The application does not auto-refresh provider data, and live provider/billing behavior and manual UI review remain unverified. Phase 07 is complete within the locally verifiable acceptance scope. Do not begin Phase 08 until the user explicitly approves.

## Final integration review — 2026-12-20

- OpenAI model pages currently list `gpt-6-luna` and `gpt-6.1-terra`, Responses streaming/function calling, 1,050,000-token context windows, and standard short-context rates of $0.10/$0.50 and $1.00/$5.00 per million input/output tokens. Local seeded rates and context metadata match; the application output cap remains deliberately 4,096.
- Google's Gemini 3.6 Flash page lists stable `gemini-3.6-flash`, 1,048,576 input tokens, function calling/structured output, paid Standard rates of $0.75/$3.75 through 2026-12-31 and $1.50/$7.50 from 2027-01-01. Its OpenAI compatibility documentation covers Chat Completions, tools, streaming and usage inclusion. Local context and effective-dated rate metadata match.
- Sources: https://developers.openai.com/api/docs/pricing · https://developers.openai.com/api/docs/models/gpt-6-luna · https://developers.openai.com/api/docs/models/gpt-6.1-terra · https://aistudio.google.com/docs/models/gemini-3.6-flash · https://ai.google.dev/gemini-api/docs/openai · https://ai.google.dev/gemini-api/terms.
- Integration review found and fixed stale OpenAI context metadata, missing validation of incomplete Gemini streamed tool calls, and unsafe reservation release on malformed tool outputs. Malformed calls now fail closed and retain an uncertain reservation. The price timestamp is called `recorded_at`, not `verified_at`.
- Fake-SDK contract tests cover Gemini endpoint/client configuration, request/tool translation, response continuation, streaming text/tool arguments/usage, incomplete-call rejection, and client closure.
- Final validation passed: Ruff lint/format, **67 backend tests**, isolated migration/Alembic check with **16 tables**, **16 frontend tests**, typecheck, production build, and `git diff --check`.

No live provider request or account was used. Authentication, account entitlements, real tool-schema/stream behavior, billing, retention, outages/fallback and invoice reconciliation remain unverified. Manual browser/device/accessibility review also remains outstanding; none is claimed as validated.
