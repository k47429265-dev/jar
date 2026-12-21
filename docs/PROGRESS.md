# Development progress

**Last updated:** 2026-12-20 (UTC)
**Branch:** `arena/fe383269-jar`
**Current phase:** Phase 07 — Cost Management and Multi-Model Routing. Local acceptance criteria complete; provider-live and manual UI verification remain limitations. Phase 08 has not started and requires explicit user approval.

## Prior phase verification

Phase 06 — Agent Runtime and Task Planning — is complete within its documented local boundary. Its finite task runtime, persisted task state, bounded approved-tool execution, APIs/inspector, restart recovery and reconciliation have fake-provider/controlled-tool coverage. Prior validation passed: 53 backend tests, 15 frontend tests, Ruff, isolated migration/Alembic check, typecheck and production build. See `PHASE_06_COMPLETION_REPORT.md`.

## Phase 07 — Cost Management and Multi-Model Routing

### Delivered

- Provider-neutral registry and qualified model IDs; logical roles, capability/privacy metadata, explicit overrides, deterministic economical/complexity routing, and optional Gemini through the existing SDK's official OpenAI-compatible endpoint.
- Paid Gemini is only available with backend key configuration and explicit paid-billing confirmation. Keys and confirmation values remain server-side.
- Effective-dated USD rates, source links, recorded timestamps, per-request immutable rate snapshots, local usage ledger, task/conversation association, integer micro-dollar accounting, bounded estimates, usage settlement, and explicit estimate labeling.
- Serialized SQLite reservations before calls; UTC daily/monthly/per-task limits, warning thresholds, bounded output and model-call counts, uncertain holds, and fail-closed unknown-price/provider/budget handling. Production spend limits seed at zero.
- Configurable model routes, user-selected override, and opt-in pre-output fallback only after eligible transient failure and matching privacy/capability/config/pricing checks.
- Usage dashboard/policy/catalog/profile/pricing APIs and integrated UI. No chart or provider SDK dependency was added.
- Integration review hardened malformed Gemini streamed-tool-call rejection and uncertain reservation handling, aligned OpenAI context metadata to current model cards, and clarified that pricing timestamps indicate record time rather than independent verification.

### Current provider documentation checked

On 2026-12-20, official provider pages were checked for model identifiers, advertised context/capabilities, compatibility interface, and public standard prices:

- OpenAI `gpt-6-luna`: $0.10 input / $0.50 output per million tokens; `gpt-6.1-terra`: $1.00 / $5.00; both document 1,050,000-token context and Responses streaming/function calling.
- Gemini 3.6 Flash: 1,048,576-token input context and tools/structured output; $0.75 / $3.75 per million on the paid tier through 2026-12-31, $1.50 / $7.50 starting 2027-01-01. The OpenAI compatibility docs describe tools, streaming, and usage inclusion.

Code catalog, context metadata and effective-dated rates match the published values. These facts do not demonstrate live account eligibility or billing. Sources: [OpenAI pricing](https://developers.openai.com/api/docs/pricing), [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna), [GPT-6.1 Terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra), [Gemini 3.6 Flash](https://aistudio.google.com/docs/models/gemini-3.6-flash), [Gemini OpenAI compatibility](https://ai.google.dev/gemini-api/docs/openai).

### Validation

- Backend from `backend/`: Ruff lint passed, Ruff formatting check passed (37 Python files), **67 pytest tests passed**.
- Fresh isolated SQLite migration to Alembic head passed; all **16 tables** present; `alembic check` reported “No new upgrade operations detected.”
- Frontend from `frontend/`: **16 Vitest tests passed** in 5 files; TypeScript typecheck passed; Vite production build passed.
- `git diff --check` passed after final edits. No live request/account/key/paid operation was used.

### Explicitly unverified

- Live OpenAI/Gemini authentication, provider schema/stream compatibility, usage normalization, entitlements, outages/fallback, actual invoices, retention behavior and cross-provider billing.
- Manual browser/device/accessibility validation. Automated frontend checks do not establish those qualities.
- Provider-side/account-wide spend enforcement. The local ledger only covers this SQLite installation, and token totals are estimates rather than a bill.

Phase 07 is complete within the locally implemented and testable scope. These external validation limitations remain documented; no claim of live integration or billing verification is made. Do not begin Phase 08 until the user explicitly approves.

## Phase ledger

| Phase | Name | Status |
|---:|---|---|
| 00 | Research and Technical Validation | Complete as dated research; provider facts can change |
| 01 | Foundation and Repository Setup | Complete on documented runner |
| 02 | Database and Persistence | Complete on documented runner |
| 03 | AI Provider and Chat Engine | Implemented/fake-provider validated; live behavior unverified |
| 04 | User Interface and Design System | Implemented; manual device/accessibility review outstanding |
| 05 | Typed Tools, Permissions and Approvals | Implemented; automated checks pass |
| 06 | Agent Runtime and Task Planning | Complete locally; see Phase 06 report |
| 07 | Cost Management and Multi-Model Routing | Complete within local acceptance scope; see Phase 07 report |
| 08–20 | Per master specification | Not started; Phase 08 awaits explicit approval |

For runner/security context, see `TESTING.md`, `SECURITY.md`, `TECH_RESEARCH.md`, `DECISIONS.md`, `CURRENT_PHASE.md`, and phase reports.
