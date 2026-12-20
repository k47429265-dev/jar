# Architecture decision records

**Last updated:** 2026-12-20. Decisions are Phase 00 proposals unless marked otherwise; implementation has not begun.

## ADR-0001 — API-first, local-first modular monolith

- **Status:** Accepted as the baseline from the master specification.
- **Decision:** One local FastAPI application with independently designed modules, React browser UI, SQLite/local files, and external inference only through explicitly approved provider adapters.
- **Context:** Single owner, low-powered laptop, no local GPU, costs/privacy/user control prioritized.
- **Alternatives:** Microservices, hosted-first backend, local LLM, distributed queue. Rejected for unnecessary operating cost and maintenance at this scale.
- **Consequences:** Keep APIs/provider interfaces clean; defer horizontal scaling and always-on services until observed requirements justify them.

## ADR-0002 — Python 3.14 line and uv

- **Status:** Proposed baseline.
- **Decision:** Start with CPython 3.14.x (current maintenance patch researched: 3.14.11) and uv-managed `pyproject.toml` / `uv.lock`.
- **Rationale:** Current official Python release and Tier 1 uv support; inspected Python dependency declarations/wheels cover 3.14. Python 3.15.3 is newer but its release is very recent; prefer the more mature supported line until a real clean install proves broader compatibility.
- **Consequences:** User environment must be checked before Phase 01; lock and clean-install test required there. Do not treat the Arena Python 3.11 runtime as the target environment.

## ADR-0003 — React/Vite/Tailwind browser frontend

- **Status:** Proposed baseline.
- **Decision:** React 19 + TypeScript 6 + Vite 8 + Tailwind 4; Node 24 LTS.
- **Rationale:** Preserves the specified web stack. Checked Vite/plugin/Testing Library peer metadata and Node 24 engine compatibility. Keep a browser app first; defer desktop.
- **Consequences:** Use package lock, small bundles, lazy feature loading. shadcn/ui, Monaco, animation and charts are opt-in/later, not baseline installs. Recheck TypeScript 7 when official docs and integration support mature.

## ADR-0004 — SQLite first; add async DB driver only when justified

- **Status:** Proposed baseline.
- **Decision:** SQLite with SQLAlchemy and Alembic, runtime FTS5 feature check. Start with SQLAlchemy's standard SQLite driver/synchronous DB access; keep HTTP provider calls async. Add aiosqlite only if measured concurrent usage or latency justifies it.
- **Rationale:** One-user desktop workload and low write concurrency; fewer DB layers and dependencies simplify transaction behavior. The master spec permits aiosqlite “where appropriate.”
- **Consequences:** Confirm API route execution style and DB session lifecycle in Phase 01/02, avoid blocking the event loop, test transactions and foreign keys, and support graceful FTS5 fallback.

## ADR-0005 — One provider first: OpenAI Responses API, proposed gpt-6-luna

- **Status:** Recommended; live integration not authorized or tested.
- **Decision:** First provider adapter should use the official OpenAI Python SDK and Responses API with configurable `gpt-6-luna`, streaming and function calling. Keep normalized provider contract independent and all calls server-side.
- **Rationale:** Current official catalog and function-calling guide document the model/API capability; current published token pricing is economical for ordinary low-complexity tasks; API data not used for training by default, with retention caveats noted in TECH_RESEARCH.
- **Alternatives:** Google Gemini API, Anthropic Claude API, LiteLLM/OpenRouter. Keep no second provider/router in MVP. Google free-tier content-improvement terms make it a poor default for personal/private context; other providers add scope and require separate data/pricing review.
- **Consequences:** API key, account access, quotas, region and live usage remain unverified. User approval and backend-only secret setup required before any paid/live call. Set narrow output/context budgets, explicit per-task budget, consider `store: false` where current API semantics permit, and review data controls before sending personal content.

## ADR-0006 — Custom bounded single-agent loop; no framework for MVP

- **Status:** Accepted from master spec.
- **Decision:** Implement typed task state, explicit finite state machine and bounded custom loop; no LangGraph, Agents SDK, PydanticAI, or multi-agent system initially.
- **Rationale:** Deterministic control and durable checkpoints should remain application-owned; one user and one model provider do not justify another orchestration abstraction.
- **Consequences:** Explicit iteration/call/time/cost limits, cancellation, idempotency and restart recovery become first-class code/tests.

## ADR-0007 — E2B research candidate only for future cloud execution

- **Status:** Candidate, not selected/activated.
- **Decision:** Keep E2B at top of Phase 10 evaluation due documented Firecracker microVM isolation, network control and granular runtime billing. Compare again with Daytona and current alternatives immediately before implementation.
- **Consequences:** No account creation, SDK dependency, credit consumption, or secrets uploaded. Phase 10 must assess DPA/subprocessors/retention, networking and preview isolation, lifecycle, spending controls and exact current plan limits, then obtain authorization.

## ADR-0008 — Keyword retrieval before semantic search

- **Status:** Accepted from master spec.
- **Decision:** SQLite FTS5 for initial keyword/phrase retrieval if target SQLite build supports it; evaluate embeddings and vector search only after a measured retrieval gap and budget/privacy review.
- **Rationale:** Avoid additional database complexity and embedding cost for a single-user MVP.

## Decision log policy

Record future changes with status, context, decision, alternatives, date, trade-offs, security/cost impact, migration or rollback path, and source links. Never silently replace the selected architecture.
