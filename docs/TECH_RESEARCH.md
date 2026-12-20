# Phase 00 — Technical research and validation

**Checked:** 2026-12-20 (UTC)
**Scope:** Read the complete master architecture specification and establish a current implementation baseline. No production code, dependencies, accounts, API keys, paid resources, or external integrations were created or activated.

## Executive recommendation

Retain the specification's API-first, local-first modular monolith. Proposed baseline: Python 3.14.x + `uv` + FastAPI/Pydantic v2 + SQLAlchemy/Alembic + SQLite; React/TypeScript/Vite + Tailwind CSS; one server-side OpenAI adapter using the Responses API with `gpt-6-luna` as the initial economical model; custom bounded orchestration and internal policy-enforced tools. Defer sandbox purchase/selection to Phase 10; E2B is the leading candidate based on current isolation and cost documentation, not a selected or enabled service.

This establishes a research-supported proposal, not proof of account eligibility or successful live API calls. Phase 01 must resolve and lock dependencies and verify clean setup; Phase 03 must do authorized provider integration tests. Phase 10 must recheck sandbox terms, security, network restrictions, data retention and pricing before any account setup.

## Specification and repository review

- Read all 25 sections, appendices, and phase criteria of `JARVIS_Master_Architecture_and_Development_Plan.docx` (about 106,000 extracted text characters).
- The repository initially contained that master specification and a five-byte `README.md`; there was no application source, dependency manifest, or existing functional integration to preserve.
- Phase 00 only was performed. No Phase 01 implementation was started.

## Available execution environment (not the user's laptop)

| Item | Observed |
|---|---|
| OS / kernel | Debian GNU/Linux 12 (bookworm), Linux 6.1, x86_64 |
| CPU / RAM | 2 reported vCPUs (Intel Xeon @ 2.60 GHz); 3.8 GiB RAM |
| Free disk on repository filesystem | 20 GiB |
| Python | 3.11.2 |
| Node.js / npm | v22.22.3 / 10.9.8 |
| Git | 2.39.5 |
| `uv` | Not installed |
| SQLite / FTS5 | SQLite 3.40.1; a direct in-memory FTS5 virtual-table creation succeeded |

This is the agent's execution container, not a verified report about the user's own laptop. The user's OS, CPU, available memory, disk, browser, and GPU were not accessible and remain unknown. The current runner has sufficient resources for documentation research but is below the recommended 8 GB design target; do not infer product behavior or performance targets from this host.

## Current official documentation and compatibility checks

Sources below are official project/provider documentation unless marked Python Package Index or npm registry (which were queried for release metadata). The latest stable package versions visible on 2026-12-20 were recorded as a candidate snapshot; they are not pinned dependencies yet.

### Python backend

- Python.org release information lists Python 3.14.11 (2026-12-08) as the latest 3.14 maintenance release and Python 3.15.3 (2026-12-08) as the current newer feature branch. We recommend the mature 3.14 line rather than adopting a newly released feature branch at project start. [Python 3.14.11](https://www.python.org/downloads/release/python-31411/) · [Python 3.15.3](https://www.python.org/downloads/release/python-3153/)
- `uv` documentation supports Python 3.14 as Tier 1 and describes `uv.lock` as a cross-platform exact-resolution lockfile. [uv Python support](https://docs.astral.sh/uv/reference/policies/python/) · [uv projects and lockfiles](https://docs.astral.sh/uv/guides/projects/)
- PyPI release metadata (queried 2026-12-20) reported current versions and `Requires-Python`: FastAPI 0.168.3 (>=3.11), Pydantic 2.14.4 (>=3.10), pydantic-settings 2.16.4 (>=3.11), SQLAlchemy 2.1.10 (>=3.11), Alembic 1.20.1 (>=3.10), HTTPX 0.29.0 (>=3.10), aiosqlite 0.22.1 (>=3.9), OpenAI SDK 3.74.1 (>=3.10), Uvicorn 0.58.0 (>=3.11), pytest 9.2.0 (>=3.10), Ruff 0.17.8 (>=3.7), uv 0.14.0. These interpreter declarations include Python 3.14; a `pydantic-core` CPython 3.14 manylinux x86_64 wheel was also present in PyPI release metadata. This is metadata compatibility evidence, **not** a resolved lockfile or execution test.
- FastAPI's current migration guidance requires Pydantic v2; its release notes describe Python 3.15 support. [FastAPI release notes](https://fastapi.tiangolo.com/release-notes/) · [Pydantic v1-to-v2 notes](https://fastapi.tiangolo.com/how-to/migrate-from-pydantic-v1-to-pydantic-v2/)
- SQLAlchemy's SQLite documentation supports `sqlite3` and `aiosqlite`; SQLite write concurrency and transaction mode need explicit configuration. SQLite FTS5 worked in this runner, but must be checked on the eventual target runtime. [SQLAlchemy SQLite dialect](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html) · [SQLite FTS5](https://www.sqlite.org/fts5.html)
- Recommendation: begin with a single synchronous SQLAlchemy SQLite session/engine for the low-concurrency local database and asynchronous HTTP for cloud calls. Add `aiosqlite` only if measurements or concurrency needs justify it. This removes an extra async DB driver without replacing the required persistence architecture.

### Frontend

- Official Node.js release table lists Node 24 as LTS and Node 26 as LTS; use Node 24 LTS conservatively because it satisfies the inspected toolchain while avoiding unnecessary runtime churn. [Node.js release status](https://nodejs.org/en/about/previous-releases)
- Vite 8.4.4 and `@vitejs/plugin-react` 6.3.1 npm metadata both require Node `^20.19.0 || >=22.12.0`; plugin React requires Vite `^8.0.0`. Vitest 5.1.2 supports Node `^22.12.0 || ^24.0.0 || >=26.0.0` and Vite 6.4/7/8. Tailwind's Vite plugin 4.3.5 lists Vite 5–8 as peer-compatible. React DOM 19.3.1 requires React `^19.3.1`; Testing Library React 16.3.3 accepts React 18/19. Node 24 meets all checked engine constraints.
- Current npm registry version metadata (2026-12-20): React/React DOM 19.3.1, Vite 8.4.4, TypeScript 6.0.3, `@vitejs/plugin-react` 6.3.1, Tailwind CSS and `@tailwindcss/vite` 4.3.5, Vitest 5.1.2, Testing Library React 16.3.3, Playwright 1.66.1. TypeScript 6.0.3 was selected for Phase 01 instead of the registry's newer 7.x release because the TypeScript 6.0 release notes describe 6.0 as the transition ahead of 7.0; the pinned frontend dependency was installed, tested and built in Phases 01–02. [React 19.3 announcement](https://react.dev/blog/2026/09/09/react-19-3) · [Vite guide](https://vite.dev/guide/) · [TypeScript 6.0 release notes](https://www.typescriptlang.org/docs/handbook/release-notes/typescript-6-0.html)
- npm package metadata established runtime/peer constraints, but installation and production build were not run. Lock exact patch versions in `package-lock.json` in Phase 01 after rechecking official release notes and clean-install compatibility.

### Initial model provider and model

- OpenAI's official current model catalog lists `gpt-6-luna`, its cost-focused model, and states its models are available through the Responses API. The current catalog states support for function tools; the official function-calling guide documents a Responses API request/response tool loop and streaming events. [Model catalog](https://developers.openai.com/api/docs/models) · [Function calling](https://developers.openai.com/api/docs/guides/function-calling) · [Responses API](https://developers.openai.com/api/docs/guides/responses)
- Recommended first integration: **OpenAI official Python SDK + Responses API + model ID `gpt-6-luna`**, kept behind a provider-neutral application interface. Use streaming and function calling; application code validates tool schemas and permissions. Model identifiers remain configurable, and the catalog must be rechecked immediately before Phase 03.
- Official current price page (checked 2026-12-20): `gpt-6-luna` input $0.10 and output $0.50 per million text tokens, below 272K context; cached input listed at $0.01/MTok. Model and price pages change; these values are estimates for planning only. [OpenAI API pricing](https://developers.openai.com/api/docs/pricing) · [OpenAI model catalog](https://developers.openai.com/api/docs/models)
- The API's documented default is that API content is not used for training unless the account opts in; abuse-monitoring logs may retain customer content for up to 30 days. Zero Data Retention / Modified Abuse Monitoring require eligibility and prior approval. Responses API application-state storage must be explicitly considered (use `store: false` where supported and required, then verify the endpoint's current semantics). Do not send unnecessary personal context. [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data)
- No account was queried, no key was available or requested, no live API request was made, and no billing was enabled. Catalog/model feature and published list price were verified; account access, quotas, regional availability, and billed behavior remain unverified.

### Provider alternatives reviewed

| Provider | Evidence and cost/data note | Phase 00 decision |
|---|---|---|
| OpenAI API | Official catalog gives a low-cost tool-capable model and documented Responses streaming/function calling. API inputs not used for training by default; default abuse-monitoring retention may be up to 30 days. | Preferred first provider; one adapter only. Do not use until user authorizes credentials and API calls. |
| Google Gemini Developer API | Official documentation describes streaming function calls. The free tier has free tokens but states content may be used to improve products; the current paid tier states content is not used to improve products. Example `gemini-4-hydrogen` published price: $1.50 input / $7.50 output per MTok. [Pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Function calling](https://ai.google.dev/gemini-api/docs/function-calling) | Viable later adapter after data controls and current cost revalidation; do not send personal/private content on the free tier by default. No dependency now. |
| Anthropic Claude API | Official docs describe Messages API, streaming and tool use. Example `claude-haiku-5-5` costs $0.10 input / $0.50 output per MTok for prompts up to 100,000 tokens; tool definitions add input tokens and longer prompts have different pricing. [API overview](https://docs.anthropic.com/en/api/overview) · [Pricing](https://docs.anthropic.com/en/docs/about-claude/pricing) | Viable later; don't add a competing provider/router in the MVP. |

No provider has been tested using credentials. Cost comparisons are not benchmarks of answer quality; measure quality/cost on a versioned evaluation set before routing among providers.

### Cloud execution candidate

- E2B documents Firecracker microVMs, sandbox lifecycle/cleanup and per-second compute pricing; the current docs list a $0/month Hobby plan with a one-time $100 credit and usage billing while sandboxes run. The documented example rate yields about $0.109 for one hour at 2 vCPU / 0.5 GiB RAM, or approximately $0.009 for 5 minutes; disk plan limits and billing rules apply. Credits are finite, not a permanent free tier. [E2B billing](https://docs.e2b.dev/billing) · [Sandbox isolation/security FAQ](https://docs.e2b.dev/faq/security-and-compliance) · [Network control](https://docs.e2b.dev/network/internet-access)
- Candidate only, **not selected or activated**. Before Phase 10, review current DPA/subprocessors/retention, outbound network policy, preview-origin isolation, plan limits, lifecycle cleanup, provider keys, and whether an account/spending limit is needed. Avoid sending private documents or secrets into a sandbox by default.
- Daytona was also reviewed: docs describe isolated Linux containers or VMs and resource-based billing, with tier-dependent resource quotas and disk billing. More plan details need verification at Phase 10. [Daytona sandboxes](https://www.daytona.io/docs/en/sandboxes/) · [Daytona billing](https://www.daytona.io/docs/en/billing/)

## Cost model (USD planning scenarios, checked 2026-12-20)

Assumption per ordinary text request: 10,000 input tokens + 2,000 output tokens, no cached tokens, no image/audio, no web search, no retries, no additional tool round trips, and no taxes or exchange conversion.

| Route | Published input/output per MTok | Approx. per request | 100 such requests/month |
|---|---:|---:|---:|
| OpenAI `gpt-6-luna` | $0.10 / $0.50 | $0.002 | $0.20 |
| OpenAI `gpt-6.2-sol` | $2.00 / $10.00 | $0.04 | $4.00 |
| OpenAI `gpt-6.3-astra` | $8.00 / $40.00 | $0.16 | $16.00 |
| Anthropic `claude-haiku-5-5` (prompt ≤100K) | $0.10 / $0.50 | $0.002 (plus tool-schema tokens) | $0.20 (plus tool-schema tokens) |
| Google `gemini-4-hydrogen` (paid) | $1.50 / $7.50 | $0.03 | $3.00 |

All are arithmetic estimates from published per-token prices, not quotes or actual bills. Google free tier is excluded from the private-data scenario because its terms state content may be used to improve products. Real tasks can be more expensive: agent/tool loops resend prompts and tool schemas, and reasoning tokens, caching, images, built-in tools, audio, rate limits, provider updates, taxes, and exchange rates affect charges. The initial strategy is one lower-cost model, small context, capped output, explicit per-request/task budgets, no automatic fallback, and paid work disabled until separately approved. A provider-side spending limit is advisable where available. No service has been activated.

## Architecture decisions

1. Modular monolith, one local backend; no microservices/Redis/queue at this scale.
2. Local SQLite + files, FTS5 keyword retrieval first; no vector extension or embedding spend until retrieval measurements show need.
3. Provider-neutral adapter, but exactly one live provider initially. Responses API interface implementation remains isolated from orchestration.
4. Custom bounded single-agent loop and typed state, not an agent framework or multi-agent system.
5. Deterministic permissions, approvals, budgets, scoped file access and idempotency are application responsibilities.
6. React web app first; desktop packaging and optional voice/browser integrations remain later phases.
7. Keep sandbox unselected until Phase 10; cloud code execution is never the JARVIS host process.

## Risks / limitations and gates

- Actual end-user laptop and supported OS are unknown. Recheck compatibility on that machine before selecting desktop packaging or promising resource use.
- The actual provider catalog/account plan may differ by region, workspace, future catalog changes, or feature access. A successful authorized, bounded integration test is still required in Phase 03.
- Version metadata and peer ranges are not the same as cross-platform validation. Phase 01 resolved locks, clean installs and tests on the Arena runner; the user's target laptop and Python 3.14 / Node 24 combinations remain unverified.
- Privacy policies and public prices are dynamic; do not treat a provider's training statement as a no-retention guarantee.
- The user's maximum monthly budget is unknown. The example values in the master spec are not configured limits; ask before setting paid defaults.
- E2B's starter credits are not proof of a permanently free or suitable service. Do not create an account or activate a sandbox without approval.

## Verification ledger

| Verification | Result |
|---|---|
| Full specification read | Yes; document extracted and all sections reviewed |
| Repository baseline reviewed | Yes; documentation-only repository before this Phase 00 output |
| OS / hardware inspection | Runner inspected; confirmed not user's target device |
| Official framework/provider docs reviewed | Python, FastAPI, Pydantic, SQLAlchemy/SQLite, uv, React, TypeScript, Vite, Node, OpenAI, Google, Anthropic, E2B and Daytona; URLs above |
| Runtime/package metadata compatibility | Python requires-python, CPython 3.14 wheel presence, npm engines/peer dependencies checked; no install/lock/build executed |
| FTS5 | Runner's SQLite 3.40.1 successful; target laptop unverified |
| Model ID, streaming, tools | `gpt-6-luna` present in official catalog and Responses/function-calling docs; no live request |
| Current price | Official pages checked; planning estimates listed above |
| API key / sandbox / paid activation | None; no credentials, accounts, live calls, sandbox or purchase |
| Automated tests | Not applicable to docs-only Phase 00; no tests run and none claimed |

## Phase 01 revalidation addendum — 2026-12-20

Official setup documentation was revisited immediately before implementation:

- FastAPI first steps and testing: https://fastapi.tiangolo.com/tutorial/first-steps/ · https://fastapi.tiangolo.com/tutorial/testing/
- Pydantic Settings: https://docs.pydantic.dev/latest/concepts/pydantic_settings/
- uv project/lockfile: https://docs.astral.sh/uv/guides/projects/
- Vite: https://vite.dev/guide/ · Tailwind with Vite: https://tailwindcss.com/docs/installation/using-vite
- React 19.3: https://react.dev/blog/2026/09/09/react-19-3 · TypeScript 6.0: https://www.typescriptlang.org/docs/handbook/release-notes/typescript-6-0.html

Phase 01 pinned and installed FastAPI 0.168.3, Pydantic Settings 2.16.4, Uvicorn 0.58.0, python-dotenv 1.2.4, pytest 9.2.0, Ruff 0.17.8 and `httpx2` 2.18.1 (test-only). Frontend packages were pinned to the already researched stable versions in `frontend/package.json` and resolved by npm. Node 22.22.3 meets the checked Vite/Vitest/jsdom engines. The current Starlette TestClient emitted a deprecation warning with `httpx`; its runtime message recommended `httpx2`, so the test dependency was switched and the warning disappeared.

An attempt to install Python 3.14.11 with uv failed because the execution container could not validate the GitHub Python-build-standalone certificate chain. TLS verification was not disabled. To complete the foundation on a tested runtime, `backend/pyproject.toml` declares Python >=3.11 and the project was installed/tested on the available Python 3.11.2. This does **not** establish that the user's laptop has Python 3.11+, nor that Python 3.14 works in this checkout; both remain explicit compatibility gates.

## Phase 02 persistence research addendum — 2026-12-20

Official documentation and registry metadata reviewed before selecting/pinning persistence dependencies:

- SQLAlchemy SQLite dialect (2.1 docs): https://docs.sqlalchemy.org/en/21/dialects/sqlite.html — uses the built-in pysqlite driver; configure SQLite connection behavior through SQLAlchemy connection events, including foreign-key enforcement.
- Alembic migration tutorial: https://alembic.sqlalchemy.org/en/latest/tutorial.html — migration environments are source-controlled, application-aware environments; `env.py` is the correct place to select/provide the connection and metadata.
- Pydantic validators: https://docs.pydantic.dev/latest/concepts/validators/ — field/model validators can enforce request-boundary constraints.
- PyPI package metadata checked directly for SQLAlchemy 2.1.10 (`Requires-Python >=3.11`) and Alembic 1.20.1 (`>=3.10`); both declare Python 3.11–3.15 classifiers in the registry metadata. `uv` resolved and installed the exact pins on the available Python 3.11.2.

Decision retained from ADR-0004: synchronous SQLAlchemy/pysqlite behind synchronous FastAPI route functions, one local SQLite file, Alembic before serving requests. SQLite URI/query overrides and non-SQLite URLs are rejected. User-data directory is platform-local by default and configurable by `JARVIS_DATA_DIR`. No additional driver, database service, paid dependency, provider, or credential system was added.

## Phase 03 — AI provider and chat engine

Fresh official documentation checked before integration:

- OpenAI Responses streaming guide: https://developers.openai.com/api/docs/guides/streaming-responses — Python SDK streams typed semantic events; text deltas are provisional. `response.output_text.done` is not proof of whole-response completion. Handle `response.completed`, `response.incomplete`, `response.failed`, `error`, and an iterator ending without a terminal event distinctly. This informed the adapter's completed-only persistence behavior.
- OpenAI official Python SDK: https://github.com/openai/openai-python — async client supports Responses API with `stream=True` and async iteration. Pinned official `openai==3.74.1`; SDK reads the key server-side.
- GPT-6 Luna model catalog: https://developers.openai.com/api/docs/models/gpt-6-luna — model listed as Responses API capable, text output, streaming supported, tool capability available. It is the researched default, not proof of any user's account entitlement.
- OpenAI pricing page: https://developers.openai.com/api/docs/pricing — page checked at integration time listed Standard short-context gpt-6-luna input at $0.10 and output at $0.50 per million text tokens. Price and billing status are dynamic; these are not a configured user budget.
- OpenAI data controls: https://developers.openai.com/api/docs/guides/your-data — API content not used to train/improve models by default unless opted in; abuse-monitoring logs can include content and are retained up to 30 days by default. Responses state/retention depends on endpoint/features and controls; `store: false` does not mean zero retention. ZDR/MAM requires eligibility and approval.
- Registry: PyPI metadata for OpenAI SDK 3.74.1 reports Python >=3.10. `backend/pyproject.toml` and `backend/uv.lock` pin the SDK.
- Frontend npm registry metadata checked for `react-markdown` 10.1.0, `rehype-highlight` 7.0.2 and `highlight.js` 11.13.0. These render Markdown/code; raw HTML support is not enabled.

### Applied implementation choices

- Provider-neutral normalized contract with a real OpenAI Responses adapter and deterministic fake provider.
- Server-side `OPENAI_API_KEY`; the UI gets only readiness and configured model IDs. Model selection is constrained by backend `JARVIS_OPENAI_MODELS` JSON list; `JARVIS_OPENAI_MODEL` chooses a default.
- Conversation-aware context includes up to the most recent 30 turns under a 60,000-character total budget; response output is capped at 4,096 tokens. Provider request uses `store: false`.
- SSE carries only application-owned `start`, `delta`, `completed`, and `error` events. Assistant messages are saved only after provider completion and include available usage. Partial output remains explicitly unsaved.
- At most two attempts total; connection, timeout, and selected 5xx failures can retry only before any text is emitted. No retry after partial output. Cancellation propagates.

### Verification boundary

No `OPENAI_API_KEY` was configured. No API account, billing, key, live request, invalid live key, quota, entitlement, region or network behavior was tested. Fake-provider tests validate local contracts and persistence but are not a real-provider integration test. Do not claim otherwise or make a live/paid call without explicit user authorization.
