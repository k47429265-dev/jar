# JARVIS architecture baseline

**Status:** Phases 01–15 are implemented within documented local boundaries. Live provider behavior and manual browser/accessibility QA remain unverified. Phase 16+ remains target architecture.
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

Optional on-demand: isolated cloud sandbox behind a provider-neutral interface.
```

Phases 01–14 are implemented within their documented local boundaries. Phase 09 generation remains proposal-first. Phase 10 adds separately configured E2B remote operations; Phase 11 uses bounded evidence from those failed runs to propose repairs. Phase 12 adds local explicit memory/document retrieval. Phase 13 adds optional external web search with evidence-linked reports. Phase 14 adds browser-native, explicit push-to-talk and device speech playback. Generated code never runs in the JARVIS backend. Live provider/model behavior, browser voice behavior and manual QA remain unverified; Phase 16+ is target architecture.

## Phase 10 cloud-execution boundary

The project executor owns a narrow provider-neutral interface and maps fixed `(runtime, operation)` enums to deterministic command plans. It accepts no model- or caller-supplied host shell command. E2B SDK integration is optional and fail-closed behind backend-only key/enable/budget configuration. Source synchronization reuses the filtered managed-project ZIP export and revalidates project-relative paths, allowed roots and byte/count limits. The integration passes no backend environment variables to the sandbox. Build/test jobs run outside the request loop; API state/logs are bounded, per-operation approval is required, runtime duration and concurrency are limited, and cleanup is explicit with provider timeout fallback. Public preview is separately disabled by default and requires explicit operator opt-in.

Execution history and artifacts are currently in-process memory, so this is not a durable job queue; provider timeout is the restart cleanup backstop. Cloud price estimate is not a provider hard cap. See `PHASE_10_ARCHITECTURE_REVIEW.md` for network/DNS, preview exposure, state-loss and external-verification limitations.

## Phase 11 repair boundary

Automatic debugging starts only from a failed, project-owned Phase 10 build/test execution. Deterministic code classifies and bounds diagnostic evidence, masks common credential-like lines, and selects a small source/test context. A metered provider returns a strict structured patch for existing selected `source/` files only; tests are read-only, and logs/source remain untrusted data. The reviewed patch is proposal-only until exact content/base hashes are revalidated, the user approves, and a pre-repair project snapshot is created. Repair history stores attempt/failure fingerprints and validation metadata, not logs or source patch bodies. Attempt limits and duplicate-patch detection are enforced locally. Actual rechecks use only separately approved Phase 10 sandbox operations. Only all required successful build/test outcomes can be marked verified. See the Phase 11 architecture review for residual limits.

## Trust boundaries and data flow

1. UI submits typed input and attachment metadata to a local API. Bind to loopback by default for the eventual local deployment, validate origins, and never put provider secrets in browser code.
2. Backend identifies conversation/project scope and builds a bounded context from relevant local records. External documents and tool output remain marked untrusted data.
3. Before a model call, server checks model capability, approved provider/data classification, budget, timeout, and cancellation. Only minimum required information is sent over TLS to a configured provider.
4. Model tool output is an untrusted proposal. Parse strict schemas; verify registry membership, scope, deterministic policy and budget; bind approval to exact operation/target/arguments; then execute.
5. Persist observable task state/checkpoints and results. Do not persist private chain-of-thought. A consequential ambiguous failure must be reconciled rather than blindly replayed.
6. Phase 10 remote operations run only in a separately configured cloud sandbox, never in the JARVIS backend process. Synchronization is limited to vetted project export roots; fixed operation plans, resource/time/network controls, separately gated preview origins and explicit cleanup apply. Live provider behavior remains unverified.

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

No agent framework, multi-agent delegation, semantic/vector database, scheduler, MCP client, desktop shell, browser automation, local LLM, second sandbox provider, or fake feature pages. Phase 14 adds browser-native, explicit push-to-talk; external/provider-backed voice, continuous listening, wake words and local audio models remain deferred pending fresh research and acceptance criteria.

## Implemented phase boundaries

**Phase 01:** reproducible Python/npm lockfiles, validated configuration, redacting JSON logs, `GET /api/v1/health`, minimal React shell, error boundary, Vite proxy, loopback/CORS validation, tests.

**Phase 02:** platform-local SQLite path, SQLAlchemy/Alembic, settings/conversation/message models, repositories/services, versioned API, persistence UI, backup preparation, and tests.

**Phase 03:** normalized provider contracts and OpenAI Responses streaming adapter, server-only key/model config, conversation-aware SSE chat, completed-only assistant persistence with usage metadata, Markdown/code frontend, and fake-provider tests. Live API usage is not verified without credentials.

**Phase 04:** responsive React workspace shell, accessible navigation, saved conversation history, system/light/dark theme preference and delete confirmation through the existing safe settings API, responsive CSS design tokens, keyboard shortcuts, reduced motion, browser-local low-resource toggle, and Radix destructive-action dialog. Existing API, database, SSE and persistence architecture is preserved. Manual target-browser/device and assistive-technology QA remain outstanding.

**Phase 05:** central Pydantic tool registry, strict typed input/output validation, backend permissions, exact-action expiring single-use approvals, execution deadlines, validated safe results, minimal operational audit, admin-configured filesystem boundaries, current-time/calculator/truthful project-listing/approved-workspace file tools, structured OpenAI function calls, and visible chat activity/approval controls. Project management remains future scope; no live provider call was made. Windows file operations fail closed until safe native handle support exists.

**Phase 06:** custom async finite-state task runtime persisted to SQLite; bounded plan, registered-tool steps and dependencies; runs, durable progress events/checkpoints; pause/resume/cancel; persisted approval and user-input waits; bounded retries and repeated-action detection; restart recovery; reconciliation for uncertain non-read-only work; task APIs and inspector. Every operation is revalidated and dispatched by the Phase 05 registry/policy/approval service. Results are verified from validated tool outcomes, and completion summaries include only verified steps. Automated checks use fake providers/controlled tools; no live provider call was made.

**Phase 07:** provider registry and logical roles, deterministic complexity routing/model overrides, optional paid-confirmed Gemini-compatible provider, provider/model capability and privacy profiles, effective-dated USD token prices, local per-request usage ledger, serialized daily/monthly/task budget reservations, output/call caps, warnings, fail-closed unknown-cost/config handling, opt-in pre-output fallback, usage APIs and dashboard. All estimates remain estimates; local limits are not provider-side hard caps. Backend/fake-provider tests validate local behavior only. Live compatibility, account entitlement, current model/pricing facts, actual bills and invoice reconciliation are unverified; see [`PHASE_07_COMPLETION_REPORT.md`](PHASE_07_COMPLETION_REPORT.md).

**Phase 08:** project catalog and UUID-isolated directory layout, bounded text file APIs/tree/search/compare, lazy editor with tabs and unsaved state, integrity-checked snapshots/restore, and safe curated ZIP import/export. File/archive size limits are configurable; project control metadata/snapshots/artifacts remain out of exports. No new dependency or migration. Manual visual/accessibility/device QA remains outstanding; see the Phase 08 architecture review and completion report.

**Phase 09:** metered structured planning and source proposal/apply; generated code is not run by the planner itself.

**Phase 10:** optional E2B sandbox adapter, allowlisted project synchronization, fixed Python/Node operations, bounded logs/status/cost estimate, cleanup and opt-in public preview. Provider/account activation is disabled and unverified; in-memory state is not durable. See Phase 10 review/report.

**Phase 11:** bounded failure classification, redacted diagnostic extraction, relevant-file selection, strict source-only repair proposals, snapshot-backed explicit apply, persisted attempt/failure history, repeat/unchanged-failure detection, configurable limits and separately approved build/test revalidation. Only verified successful results are marked verified. See Phase 11 review/report.

**Not implemented / still gated:** Phase 16+ roadmap modules; project delete/rename remain out of scope. Phases 13–15 are complete within their documented local limitations; stop and wait for explicit approval before Phase 16.

## Phase 12 memory and knowledge boundary

The local persistence module now owns explicit `MemoryEntry`, `KnowledgeDocument`, `KnowledgeChunk`, and `ConversationSummary` tables. Memory categories are user-managed and scoped by personal/project identifiers. Document original bytes are ephemeral: the backend validates/extracts text, stores bounded overlapping chunks and source locations, then discards the upload. A local normalized keyword overlap ranker supplies only top excerpts to chat. Provider context therefore contains short retrieved passages rather than full documents; citations are appended using stored source metadata. Deletion removes document/chunk rows from active search; reindex is a replacement upload. Long conversations receive an extractive digest and use it with the newest 12 turns. Private chat skips history writes, memory/document retrieval, explicit memory creation and summary refresh.

Phase 12 adds pypdf only for PDF text extraction; OOXML is parsed with stdlib ZIP/XML. No embedding/vector store or FTS5 dependency is introduced. Current limitations include no `.xls`, no OCR, token-overlap (not semantic) ranking, no benchmark corpus, and no source-byte retention. See `PHASE_12_ARCHITECTURE_REVIEW.md`.

## Phase 13 external research boundary

Phase 13 adds `ResearchService`/`SearchProvider` as a provider-owned, non-persistent research path and one Tavily Search API adapter. The UI checks provider readiness and submits explicit bounded query requests; `JARVIS_TAVILY_API_KEY` remains server-side and is not included in status or response payloads. Search is disabled when the optional secret is absent. External provider costs/data processing require separate user review and authorization.

The application consumes bounded search-result content returned by Tavily. It does not fetch arbitrary result URLs or follow redirects. Public HTTPS source links are validated, de-duplicated, and ranked using a documented official-domain heuristic. Result page text is untrusted and is rendered as text only; report Markdown prose is escaped. Research output has no connection to the tool registry, project filesystem, or policy changes. No LLM synthesis is run; the report presents cited evidence excerpts and explicitly declines to adjudicate conflicts.

Publication timestamps are provider metadata. Parseable dates older than 365 days are marked stale; missing/unparseable values are shown as unknown/unassessed. This generic age cutoff does not establish source accuracy and is not an authoritative freshness rule for fast-changing domains. Retrieval failures remain explicit; report/results are returned to the caller and not stored in SQLite. No schema migration was needed. The live provider/account/data path and manual UI/accessibility checks remain unverified; see Phase 13 report and review.


## Phase 14 voice boundary

The browser-only Phase 14 voice flow is documented in [`PHASE_14_ARCHITECTURE_REVIEW.md`](PHASE_14_ARCHITECTURE_REVIEW.md). Web Speech API recognition receives the user-selected live microphone track when the browser supports it; on-device mode is default and browser-managed processing requires explicit opt-in. Only a reviewed final transcript is submitted through the normal metered/policy-controlled chat stream. Browser SpeechSynthesis provides optional playback and interruption. Capture is bounded and released on stop, end/error, timeout, disable, conversation switch and unmount. No backend audio endpoint, audio persistence, credential, new dependency, wake word or background capture is introduced. Browser/API support and target-device behavior remain unverified.


## Phase 15 creative artifact boundary

The Creative Studio is a separately lazy-loaded UI backed by a local artifact/job service. Deterministic renderers create Markdown, DOCX, PPTX, XLSX, PDF, SVG chart/diagram and PNG poster outputs. A SQLite registry stores bounded metadata; artifact bytes live in a private app-data directory written atomically, checked against recorded byte length/SHA-256 on read, and served only through explicit download routes. Job processing is bounded and asynchronous within one process; queued/running jobs recover as failed after restart rather than pretending to resume.

Image generation/edit uses an optional OpenAI adapter, disabled by default and invoked only when both server-side enable/key configuration and per-job paid/data-transfer authorization are present. This path does not use the existing token budget ledger or promise a provider-enforced spend cap; the UI discloses that limitation before submission. Failed provider jobs create no artifact. Video is not implemented without a reliable estimated-cost-before-confirmation flow. Optional generated audio is deferred pending a current supported provider/API lifecycle review; browser speech playback remains in Phase 14. See ADR-0024 and Phase 15 review.
