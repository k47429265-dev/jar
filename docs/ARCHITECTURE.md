# JARVIS architecture baseline

**Status:** Phases 01–09 are implemented within documented local boundaries. Phase 09 live-provider output quality and manual browser/accessibility QA remain unverified; Phase 10+ remains target architecture.
**Source of truth:** Master specification sections 3–14.
**Updated:** 2026-12-20.

## Goals and constraints

- Local-first single-user assistant; large inference runs through approved cloud APIs.
- Low-powered consumer laptop, no dedicated GPU or local LLM requirement.
- Correctness, security, user control, reliability, and low API spend take precedence over autonomy.
- Modular monolith first. One local backend owns orchestration, policy, task state and persistence.
- The model may suggest actions; deterministic application code validates and authorizes every action.

## Logical components

```text
React + TypeScript browser UI
  └─ local versioned REST API / streaming events
       └─ FastAPI modular monolith
            ├─ API routes + Pydantic contracts
            ├─ application services / conversation and task use cases
            ├─ provider-neutral model interface
            │    └─ initial adapter: OpenAI Responses API (implemented; live call unverified)
            ├─ bounded agent runtime / explicit state transitions
            ├─ tool registry → schema validation → policy → approval → execution
            ├─ cost reservations, usage ledger, audit events
            ├─ SQLite (SQLAlchemy/Alembic) + FTS5 where supported
            └─ local files/artifacts in an app-owned data directory

Later, on-demand only: isolated cloud sandbox behind a provider-neutral interface.
```

Phases 01–09 are implemented within their documented local boundaries. Phase 09's provider-backed software planner uses the existing metered provider interface, strict structured outputs, a bounded selected project context, and grouped source generation. It returns a proposal without writing; explicit approval applies only the proposed paths after base-file hash checks. Project instructions are stored in project metadata. Generated code remains inert text and is never executed by JARVIS. Live provider output and manual QA remain unverified; Phase 10 sandboxing and later modules remain target architecture.

## Trust boundaries and data flow

1. UI submits typed input and attachment metadata to a local API. Bind to loopback by default for the eventual local deployment, validate origins, and never put provider secrets in browser code.
2. Backend identifies conversation/project scope and builds a bounded context from relevant local records. External documents and tool output remain marked untrusted data.
3. Before a model call, server checks model capability, approved provider/data classification, budget, timeout, and cancellation. Only minimum required information is sent over TLS to a configured provider.
4. Model tool output is an untrusted proposal. Parse strict schemas; verify registry membership, scope, deterministic policy and budget; bind approval to exact operation/target/arguments; then execute.
5. Persist observable task state/checkpoints and results. Do not persist private chain-of-thought. A consequential ambiguous failure must be reconciled rather than blindly replayed.
6. In later code execution phases, generated code runs in a separately authorized cloud sandbox, never in the JARVIS backend process. Synchronize only chosen workspace files, use resource/time/network controls, separate preview origins, and explicitly clean up.

## Runtime topology

- First release: browser UI → local FastAPI process → SQLite and local user-owned storage → approved external APIs.
- One backend process and a small number of bounded external operations. Async network I/O is appropriate for provider calls; DB approach starts synchronous/low-concurrency pending profiling.
- No microservices, Redis, Kubernetes, local model server, permanent sandbox, or hosted backend in the initial local release.
- Desktop shell, always-on workers, multi-device sync, and multi-user service are future milestones only.

## Provider boundary

The provider boundary normalizes conversation turns, text deltas, completion, token usage and provider errors. The OpenAI adapter uses the official async Responses SDK; SDK types do not escape the adapter. It sends up to the latest 30 turns (60,000-character cap), requests `store: false`, caps output at 4,096 tokens, exposes only registry-generated function schemas, and retries a bounded pre-output transient failure. Tool proposals remain untrusted until validated and authorized by the local registry/policy. A response is persisted only after confirmed completion; partial text is provisional and not saved as an assistant reply. The selected model allowlist and API key remain backend configuration. The live credential/API/schema-entitlement path is not verified.

## Persistence boundary

Phases 02–03 store a singleton non-secret settings row, conversations, and messages in `<user-data-dir>/jarvis.sqlite3`; completed assistant messages may also contain model ID and nullable input/output token counts. SQLAlchemy 2.1.10 uses built-in pysqlite and synchronous sessions; Alembic 1.20.1 owns all schema changes. `Database` sets SQLite foreign keys and a bounded busy timeout on every connection. Repositories define persistence contracts/adapters; services perform use-case validation and transaction boundaries; FastAPI routes serialize Pydantic schemas. Conversation deletion cascades to messages. Pagination is bounded offset pagination, with indexes on update chronology and `(conversation_id, created_at, id)`. Files/artifacts, FTS, tasks and memory were not included in Phase 02. Phase 05 added minimal operational tool audit and approval tables. Phase 06 adds durable task/run/step/dependency/checkpoint/event tables and links task approvals to existing exact-action approval rows; task arguments are local DB data and raw tool outputs are not stored. A local online-backup copy is prepared, but restore automation/verification, encryption and retention are future work.

## Security invariants

- The model cannot grant itself permissions or change spending policy.
- Least privilege, path canonicalization/workspace boundaries, strict tool schemas, idempotency, timeouts, and audit records are mandatory.
- Approval is exact and expires; consequential input changes require new approval.
- Credentials stay in backend-controlled/OS credential storage; never put them in logs, frontend bundles, model context, generated applications, or ordinary exports.
- Treat web pages, uploaded files, generated code, and tool outputs as untrusted. Untrusted instructions never alter policy.
- Cloud services are optional and visible. No service activation or paid request without user approval.

## Deliberate non-goals for the foundation

No agent framework, multi-agent delegation, semantic/vector database, scheduler, MCP client, desktop shell, browser automation, local LLM, sandbox provider, voice stack, or fake feature pages. These are later phases and require fresh research and acceptance criteria.

## Implemented phase boundaries

**Phase 01:** reproducible Python/npm lockfiles, validated configuration, redacting JSON logs, `GET /api/v1/health`, minimal React shell, error boundary, Vite proxy, loopback/CORS validation, tests.

**Phase 02:** platform-local SQLite path, SQLAlchemy/Alembic, settings/conversation/message models, repositories/services, versioned API, persistence UI, backup preparation, and tests.

**Phase 03:** normalized provider contracts and OpenAI Responses streaming adapter, server-only key/model config, conversation-aware SSE chat, completed-only assistant persistence with usage metadata, Markdown/code frontend, and fake-provider tests. Live API usage is not verified without credentials.

**Phase 04:** responsive React workspace shell, accessible navigation, saved conversation history, system/light/dark theme preference and delete confirmation through the existing safe settings API, responsive CSS design tokens, keyboard shortcuts, reduced motion, browser-local low-resource toggle, and Radix destructive-action dialog. Existing API, database, SSE and persistence architecture is preserved. Manual target-browser/device and assistive-technology QA remain outstanding.

**Phase 05:** central Pydantic tool registry, strict typed input/output validation, backend permissions, exact-action expiring single-use approvals, execution deadlines, validated safe results, minimal operational audit, admin-configured filesystem boundaries, current-time/calculator/truthful project-listing/approved-workspace file tools, structured OpenAI function calls, and visible chat activity/approval controls. Project management remains future scope; no live provider call was made. Windows file operations fail closed until safe native handle support exists.

**Phase 06:** custom async finite-state task runtime persisted to SQLite; bounded plan, registered-tool steps and dependencies; runs, durable progress events/checkpoints; pause/resume/cancel; persisted approval and user-input waits; bounded retries and repeated-action detection; restart recovery; reconciliation for uncertain non-read-only work; task APIs and inspector. Every operation is revalidated and dispatched by the Phase 05 registry/policy/approval service. Results are verified from validated tool outcomes, and completion summaries include only verified steps. Automated checks use fake providers/controlled tools; no live provider call was made.

**Phase 07:** provider registry and logical roles, deterministic complexity routing/model overrides, optional paid-confirmed Gemini-compatible provider, provider/model capability and privacy profiles, effective-dated USD token prices, local per-request usage ledger, serialized daily/monthly/task budget reservations, output/call caps, warnings, fail-closed unknown-cost/config handling, opt-in pre-output fallback, usage APIs and dashboard. All estimates remain estimates; local limits are not provider-side hard caps. Backend/fake-provider tests validate local behavior only. Live compatibility, account entitlement, current model/pricing facts, actual bills and invoice reconciliation are unverified; see [`PHASE_07_COMPLETION_REPORT.md`](PHASE_07_COMPLETION_REPORT.md).

**Phase 08:** project catalog and UUID-isolated directory layout, bounded text file APIs/tree/search/compare, lazy editor with tabs and unsaved state, integrity-checked snapshots/restore, and safe curated ZIP import/export. File/archive size limits are configurable; project control metadata/snapshots/artifacts remain out of exports. No new dependency or migration. Manual visual/accessibility/device QA remains outstanding; see the Phase 08 architecture review and completion report.

**Not implemented / still gated:** Phase 10 sandboxed execution, project deletion/rename, memory, and later roadmap modules. Generated code is never executed by the Phase 09 planner. Do not start Phase 10 before the Phase 09 completion report is reviewed and explicitly approved.
