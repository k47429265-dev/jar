# Architecture decision records

**Last updated:** 2026-12-20. Entries marked implemented/accepted are the current baseline; the remaining entries are decisions for later phases.

## ADR-0001 — API-first, local-first modular monolith

- **Status:** Accepted as the baseline from the master specification.
- **Decision:** One local FastAPI application with independently designed modules, React browser UI, SQLite/local files, and external inference only through explicitly approved provider adapters.
- **Context:** Single owner, low-powered laptop, no local GPU, costs/privacy/user control prioritized.
- **Alternatives:** Microservices, hosted-first backend, local LLM, distributed queue. Rejected for unnecessary operating cost and maintenance at this scale.
- **Consequences:** Keep APIs/provider interfaces clean; defer horizontal scaling and always-on services until observed requirements justify them.

## ADR-0002 — Python 3.14 preferred; support floor Python 3.11

- **Status:** Phase 01 baseline implemented; Python 3.14 validation remains open.
- **Decision:** Use `uv` with `pyproject.toml` / `uv.lock`; declare Python `>=3.11` to support the available Debian 12 runtime, while retaining Python 3.14.x as the preferred target. Do not pin an interpreter in `.python-version` until the user's target laptop is known.
- **Rationale:** Phase 00 showed the selected dependency metadata supports Python 3.14; current FastAPI/Pydantic/SQLAlchemy packages also declare Python 3.11+ support. The phase ran on Python 3.11.2. An attempt to obtain Python 3.14.11 via uv failed because GitHub's certificate chain was not trusted in this runner; TLS verification was not bypassed.
- **Consequences:** Python 3.11 compatibility is executed and verified here; Python 3.14 remains unverified in this environment and must be tested on the target/supported machine before claiming compatibility. Do not treat runner hardware/software as the user's laptop.

## ADR-0003 — React/Vite/Tailwind browser frontend

- **Status:** Proposed baseline.
- **Decision:** React 19 + TypeScript 6 + Vite 8 + Tailwind 4; Node 24 LTS.
- **Rationale:** Preserves the specified web stack. Checked Vite/plugin/Testing Library peer metadata and Node 24 engine compatibility. Keep a browser app first; defer desktop.
- **Consequences:** Use package lock, small bundles, lazy feature loading. shadcn/ui, Monaco, animation and charts are opt-in/later, not baseline installs. Recheck TypeScript 7 when official docs and integration support mature.

## ADR-0004 — SQLite, synchronous SQLAlchemy, Alembic from first persistence

- **Status:** Implemented in Phase 02.
- **Decision:** Use file-backed SQLite with SQLAlchemy 2.1.10, Alembic 1.20.1, pysqlite and synchronous FastAPI routes. Enable foreign keys and a bounded busy wait for every connection. Apply Alembic migrations before the app serves requests. Keep FTS5 as a later-phase runtime gate.
- **Rationale:** Single-user, low-write-concurrency workload; no need for an async DB driver or separate database service. SQLAlchemy sync operations run in FastAPI's worker thread for normal `def` endpoints.
- **Consequences:** The configured database must be a local file-backed SQLite database; network URLs and SQLite URI options are rejected. Continue testing transactions, foreign-key cascades, migration upgrades and concurrency behavior. Do not add aiosqlite unless measured need supports it.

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

## ADR-0009 — Starlette TestClient uses httpx2 in the test group

- **Status:** Accepted and implemented in Phase 01.
- **Decision:** Use `httpx2` only for FastAPI/Starlette `TestClient` in development dependencies, not as an application network layer.
- **Context:** The current Starlette installed for the selected FastAPI release emits a deprecation warning when `TestClient` falls back to `httpx` and directs users to install `httpx2`. The FastAPI tutorial still describes the conventional `httpx` path; the current runtime warning was verified directly. Using the newer supported test transport removes that warning without adding a production dependency.
- **Consequences:** Recheck this test-client dependency as Starlette evolves. Provider SDK/network clients remain a later phase decision.

## ADR-0010 — Private local data path and backup preparation

- **Status:** Implemented in Phase 02.
- **Decision:** Store the single SQLite file beneath the platform's per-user application-data directory by default; allow an explicit `JARVIS_DATA_DIR` override. Reject non-SQLite URLs, SQLite URI options and database-file symlinks. Apply owner-only directory/file permissions where supported. Prepare backups with SQLite's online backup API into a private subdirectory and atomically publish an integrity-checked copy.
- **Rationale:** Keep personal history out of the source checkout, preserve WAL-consistent copies, and avoid silently accepting external database/network targets.
- **Limitations:** SQLite file/backup content is not encrypted. Phase 02 prepares a local copy only; retention, off-device protection, restore automation and demonstrated disaster recovery remain future work. Common credential-like patterns are blocked, not every possible secret format.

## ADR-0011 — Minimal whitelisted settings and explicit credential screening

- **Status:** Implemented in Phase 02.
- **Decision:** Persist only `theme` and `confirm_before_delete` in a singleton settings row; reject unknown settings. Reject commonly recognizable API keys/tokens/private keys in conversation titles and message bodies before persistence, and never echo submitted values in validation responses.
- **Rationale:** Provide the requested initial preferences without turning this phase into credential management or an arbitrary settings store.
- **Limitations:** Pattern screening is defense in depth and cannot detect every credential. Users should not paste secrets into conversation text; Phase 02 does not implement secret storage.

## ADR-0012 — Normalized OpenAI Responses streaming with completed-only assistant persistence

- **Status:** Implemented in Phase 03; fake-provider validated, live provider unverified.
- **Decision:** Keep an application-owned async provider contract and implement one adapter with the official OpenAI Python SDK Responses API. Read `OPENAI_API_KEY` only in backend configuration. Return only model allowlist/readiness metadata to the UI. Stream normalized SSE events and persist assistant text only after `response.completed`; save optional model ID and usage counts. Keep provider output provisional until completion; do not persist partial output. Use `store: false`, a 4,096 output token cap, latest 30-turn / 60,000-character context, and at most one transient retry before any output.
- **Rationale:** Preserves the modular monolith, provider portability, bounded spend/context, cancellation, and consistent incomplete response handling. SDK and provider-specific events do not leak into frontend contracts.
- **Alternatives:** Expose a key to the browser (rejected); persist every partial stream (rejected because incomplete text could be mistaken as a final answer); blindly retry after text (rejected due duplicate output); use a multi-provider router (unnecessary now).
- **Consequences:** User turns survive provider failure; interrupted assistant drafts are UI-only and absent after reload. Live credential behavior, provider entitlement and charges remain unverified until an explicitly authorized user-configured test. OpenAI data retention and published prices are not guarantees of no retention/no cost; review current docs before live use.
- **Sources checked 2026-12-20:** https://developers.openai.com/api/docs/guides/streaming-responses · https://developers.openai.com/api/docs/models/gpt-6-luna · https://developers.openai.com/api/docs/guides/your-data · https://developers.openai.com/api/docs/pricing · https://github.com/openai/openai-python

## ADR-0013 — Phase 04 responsive single-screen UI and accessible primitives

- **Status:** Implemented.
- **Date:** 2026-12-20.
- **Decision:** Preserve the existing React/Vite single-screen application and safe same-origin API layer. Add Lucide React for icons and Radix Alert Dialog for destructive confirmation; implement responsive navigation, design tokens, and small interaction state directly in existing components/CSS. Keep appearance and delete-confirmation in the existing whitelisted backend settings API. Store only low-resource preference in browser local storage.
- **Rationale:** Phase 04 is one dashboard/workspace with no route-level page set, so adding React Router or TanStack Query would be unused dependency weight and a wider data-fetch refactor. CSS tokens plus a focused accessible primitive satisfy this UI scope without replacing working API/persistence behavior. Avoid generating a parallel component framework where existing custom styles already exist.
- **Alternatives:** Adopt React Router/TanStack Query and convert all existing API state (deferred until a true multi-route/cache need); full shadcn/ui scaffold (not needed for the small existing component set); a custom destructive dialog (rejected in favor of Radix focus/keyboard semantics).
- **Consequences:** Current page navigation scrolls to actual workspace sections; future independent screens should revisit routing. Low-resource mode disables decorative motion but is not a measured performance claim. Manual browser/accessibility QA remains outstanding.

## ADR-0014 — Durable custom single-agent runtime on existing SQLite and Phase 05 policy

- **Status:** Implemented in Phase 06; fake-provider and controlled-tool validated. Live provider behavior remains unverified.
- **Date:** 2026-12-21.
- **Decision:** Use a custom Python async finite-state runtime with SQLAlchemy/pysqlite and Alembic. Persist tasks, agent runs, ordered steps/dependencies, checkpoints, progress events and task-to-approval links. Keep plan creation behind the existing configured provider, with strict Pydantic plan parsing and a 12-step cap. Revalidate every operation through the Phase 05 registry and permission engine immediately before dispatch. Wait for approval/user input in persisted task states. On restart, resume safe planning/read-only work and require explicit reconciliation for ambiguous non-read-only execution.
- **Rationale:** Meets Phase 06 while preserving the local modular monolith, existing provider boundary, SQLite durability, custom bounded-loop ADR-0006 and the Phase 05 authorization boundary.
- **Alternatives:** Add LangGraph/Agents SDK/PydanticAI, a queue service, Redis, async database driver, or separate orchestrator (rejected as unnecessary architecture/dependency scope). Keep running the task solely inside chat SSE (rejected because it cannot survive disconnect/restart). Trust a model's claimed completion or retry all timeouts (rejected for correctness and duplicate-action risk).
- **Consequences:** A task's request, clarification, and validated step arguments (including proposed file content) are stored in the existing local SQLite database, which is not encrypted at rest. Raw tool output is not persisted; only sanitized summaries and state are stored. Pending input can wait until the user responds or cancels; approval expires according to existing Phase 05 TTL. Unknown/ambiguous non-read-only outcomes stop at `reconciliation_required`; the user must inspect and explicitly resolve before a new attempt. No task budget/cost ledger, provider routing, project catalog, or later-phase execution capability is added.
- **Conflict resolutions recorded before source changes:** see [`PHASE_06_ARCHITECTURE_REVIEW.md`](PHASE_06_ARCHITECTURE_REVIEW.md) for the sync-SQLite/async-loop boundary, durable approval correlation, untrusted plans, ambiguous side effects, and evidence-based summary decisions.

## ADR-0015 — Local cost ledger and privacy-gated multi-provider routing

- **Status:** Accepted for Phase 07 implementation.
- **Date:** 2026-12-20.
- **Decision:** Keep cost accounting, model catalog/role routing, and reservations inside the existing local modular monolith and SQLite database. Preserve the OpenAI Responses adapter and add optional Gemini through Google's OpenAI-compatible endpoint using the already-installed OpenAI SDK; no new provider SDK or chart dependency. Use provider-qualified model IDs, capability/privacy metadata, configurable logical roles, and explicit model overrides. Make fallback opt-in and only eligible before any streamed output.
- **Budget policy:** The user's allowed spend is unknown. Initialize daily/monthly/per-task limits to zero (fail closed) and require an explicit user-configured limit before any provider request. Do not apply example figures from the master plan as user consent. Reserve before calls; settle from reported usage; retain a reservation when outcome/usage is uncertain. The local estimate is not a provider hard cap.
- **Privacy policy:** Do not send JARVIS task or conversation content through the Gemini unpaid service because its terms allow submitted content to be used to improve products and to be human-reviewed. Only surface Gemini when `GEMINI_API_KEY` is configured and the operator explicitly attests that the key uses the paid service. A provider key is never exposed to the UI. OpenAI use also carries the documented abuse-monitoring/retention caveats.
- **Pricing policy:** Seed time-effective text-token rates from official sources and retain the source URL, recorded timestamp, and effective dates. The UI/API allow local versioning but do not claim that the entered values are independently verified. Requests without an active valid price record are blocked rather than treated as zero-cost. Estimates use a conservative request bound and are labelled estimates; final charges may differ due to provider tokenization and billing details.
- **Rationale:** Satisfies Phase 07 while retaining existing authorization and task runtime boundaries, preventing implicit spend, and avoiding unnecessary SDK/UI dependencies.
- **Alternatives:** Unbudgeted defaults (rejected because user maximum spend is unknown); assume free Gemini tier is private (rejected based on official terms); unconditional fallback (rejected because it bypasses user provider/privacy choice); replace OpenAI with a new SDK or add a router framework (rejected as excess dependencies and migration risk).
- **Consequences:** Existing provider calls are disabled until local budgets are configured. Real account entitlements, token billing, and Gemini schema compatibility remain unverified without an explicitly authorized live test. See [`PHASE_07_ARCHITECTURE_REVIEW.md`](PHASE_07_ARCHITECTURE_REVIEW.md).
- **Sources checked 2026-12-20 and rechecked during final Phase 07 review:** https://ai.google.dev/gemini-api/docs/openai · https://aistudio.google.com/docs/models/gemini-3.6-flash · https://ai.google.dev/gemini-api/terms · https://developers.openai.com/api/docs/pricing · https://developers.openai.com/api/docs/models/gpt-6-luna · https://developers.openai.com/api/docs/models/gpt-6.1-terra. Current public prices/model metadata matched the catalog; no live provider call or invoice was verified.

## ADR-0016 — Isolated project directories with bounded file and archive APIs

- **Status:** Implemented and locally acceptance-tested for Phase 08.
- **Date:** 2026-12-20.
- **Decision:** Keep projects under the existing application data directory, one UUID-named directory per project, with `source/`, `tests/`, `documentation/`, `snapshots/`, `artifacts/`, `project.json`, and `project_summary.md`. Store metadata as local JSON and source content as files; no new database tables or production dependencies. Expose only project-relative allowlisted UTF-8 text operations. Keep project tooling separate from admin-approved workspace roots.
- **Archive policy:** Import archives as bounded raw ZIP requests, validate every entry (relative path, no traversal/absolute/Windows separators/symlinks/duplicates, allowed content roots and text suffixes, per-file/total size, UTF-8 and heuristic credential screening) before project creation. Export selected-project eligible source/tests/documentation and summary only; omit control metadata, snapshots, artifacts, secrets/hidden files and oversized files.
- **Editor/snapshot policy:** Lazy-load the built-in monospaced editor when Projects opens; preserve tab drafts and show dirty state. Snapshot manifests hash eligible files; restore verifies all entries before mutation and creates a pre-restore rollback snapshot. Files over the configured editor cap are warned about and excluded from search, snapshots and ZIP export; restore preserves uncaptured oversized files.
- **Rationale:** Satisfies the specified local project management and safety boundaries without introducing a database migration, broad filesystem permission, editor package or code execution surface.
- **Alternatives:** Put project content into the application database (unnecessary duplication/large text blobs); export entire project root (would leak operational metadata/snapshots/artifacts); use `extractall` (unsafe); install Monaco or a full IDE framework (unnecessary weight for the Phase 08 file editor); expose arbitrary paths (rejected).
- **Consequences/limitations:** Project contents and snapshots are plaintext and not encrypted at rest; screening is heuristic. The editor has no language tooling or external-edit conflict handling. There is no project delete/rename or snapshot quota. The local API is unauthenticated and must remain loopback-only. Manual browser/device/accessibility QA remains outstanding. See `PHASE_08_ARCHITECTURE_REVIEW.md`.

## ADR-0017 — Preview-first metered software generation in managed projects

- **Status:** Accepted and implemented for Phase 09 local acceptance; live provider output quality remains unverified.
- **Date:** 2026-12-20.
- **Decision:** Use the existing provider registry, model allowlist, structured function-call interface, and local cost reservation for requirements planning and source generation. Validate a bounded project-relative manifest; generate no more than four files per source call. Keep proposals outside project storage until a separate user-approved apply request. Restrict context to user-selected, size-bounded project files; persist project-specific instructions in the existing private project metadata. Guard updates with SHA-256 base-content comparison and touch only the approved manifest paths.
- **Safety boundary:** Generated content is inert UTF-8 text during Phase 09. JARVIS does not execute files as part of generation or apply. Path, file-size, credential/private-key and project workspace validation are repeated at proposal/apply boundaries. Unselected existing files are not eligible for overwrite. Phase 10 adds separately approved, opt-in cloud execution; never use the JARVIS host process for untrusted project code.
- **Rationale:** Delivers useful real project plans and source while preserving existing local-first storage, privacy/cost controls, project isolation, and explicit human control. Uses no additional production dependency or database migration.
- **Alternatives:** Write model output directly into files (rejected because there is no review boundary); stream model output as executable tasks (rejected because Phase 09 does not authorize code execution); persist proposal drafts in a new database schema (deferred; client receives the proposal and must explicitly apply it); add a generation framework/SDK (rejected because existing metered adapters suffice).
- **Consequences/limitations:** Multiple provider calls are charged under the existing metering and budget policy; output remains provisional until the API completes. Proposal content is held in the UI only until apply/refresh. There is no durable resumable generation job or live token-level progress stream. Live provider compatibility and generated-output quality are unverified because no paid/live call was authorized. Automated/local Phase 09 acceptance is complete; the detailed report records the remaining manual/live limitations.

## Decision log policy

Record future changes with status, context, decision, alternatives, date, trade-offs, security/cost impact, migration or rollback path, and source links. Never silently replace the selected architecture.

## ADR-0018 — Provider-neutral cloud execution with E2B as the initial adapter

- **Status:** Implemented and locally acceptance-tested for Phase 10; live provider use remains disabled/unverified.
- **Date:** 2026-12-20.
- **Decision:** Add a narrow `SandboxProvider`/`Sandbox` protocol and implement E2B using the official Python SDK, pinned at `e2b==2.68.0`. Keep route/service code provider-neutral. Use managed-project export as the only upload source. Accept runtime/operation enums only and map Python/Node build/test/preview to fixed command plans; never execute caller/model-supplied commands on the host. Keep the integration fail-closed with no account/key/operation activation by default.
- **Safety/cost controls:** Backend-only `E2B_API_KEY`, `JARVIS_SANDBOX_ENABLED=false`, `JARVIS_SANDBOX_PREVIEW_ENABLED=false`, 600-second provider timeout, one active job, project path/file/count/size revalidation, registry-only package egress, no JARVIS environment-variable propagation, 64 KB command/API logs, 10 MB upload/artifact bounds and explicit cleanup with provider timeout fallback. Require a configured per-run local cost estimate threshold before the operation; it is not a provider hard cap or durable ledger. Public preview explicitly opts into public traffic and displays the URL/expiry warning; anyone who learns the URL can access it until sandbox destruction.
- **Rationale:** Satisfies the provider-neutral cloud-execution vertical slice with the Python SDK already used in backend. E2B documents create/connect/kill/timeout, file transfer, command output, network controls and isolated preview hosts. E2B makes it straightforward to keep all generated code away from the JARVIS host. The protocol permits replacing it.
- **Alternatives:** Daytona remains a viable alternative with containers and VM sandboxes. Modal is not selected for this app-oriented workflow. Local subprocess execution is rejected; unrestricted command requests are rejected; no account creation/service activation is authorized by Phase 10 implementation approval alone.
- **Consequences/limitations:** E2B accepted as a design/provider adapter, not live-vetted service. DPA/subprocessors/retention/region/account plan/entitlement/pricing and actual billing not verified. Egress domain filtering has DNS/shared-endpoint caveats. Build/test/status/artifacts are process-memory state, not durable across backend restart. No provider daily budget or account-wide spend cap. User setup and gates in `SANDBOX_EXECUTION_SETUP.md`.
- **Sources reviewed 2026-12-20:** https://github.com/e2b-dev/E2B/blob/main/packages/python-sdk/README.md · https://pypi.org/project/e2b/ · https://docs.e2b.dev/sandbox · https://docs.e2b.dev/filesystem/upload · https://docs.e2b.dev/commands · https://docs.e2b.dev/network/internet-access · https://docs.e2b.dev/network/public-url · https://docs.e2b.dev/network/restrict-public-access · https://e2b.dev/pricing · https://www.daytona.io/docs/en/sandboxes/. Public docs were reviewed only; no live request/account action occurred.

## ADR-0019 — Evidence-based, snapshot-backed project repair

- **Status:** Implemented and locally acceptance-tested for Phase 11; live provider/model and cloud validation remain unverified.
- **Date:** 2026-12-20.
- **Decision:** Reuse the existing metered `ProviderRegistry` and Phase 10 sandbox service for repair. Accept only a failed project-scoped build/test execution; deterministically classify and bound/scrub logs, rank related managed-project files, and ask the existing structured-tool provider for complete patches to selected existing `source/` paths. Tests are read-only context and cannot be removed or weakened through this flow. Keep the generated patch proposal-only until explicit user approval.
- **Apply and verification:** Check the stored proposal digest and current SHA-256 base content, create a project snapshot before writing, and apply only the reviewed source files. Revalidation requires a separate explicit Phase 10 build/test sandbox request. Track attempt/failure fingerprints and results in a bounded private per-project metadata file, excluding it and its contents from project exports. Mark verified only after all required operations exit successfully.
- **Limits:** `JARVIS_DEBUG_MAX_ATTEMPTS` defaults to 3 and is constrained to 1–5 per identical failure signature. Reject reuse of a failed execution and identical patch repetition; record unchanged failure fingerprints. The per-project history has a 256-attempt hard cap. No repair code executes in the JARVIS process.
- **Rationale:** Implements the master Phase 11 correction loop while preserving Phase 07 metering, Phase 08 project boundaries, Phase 09 review/approval, and Phase 10 isolation. A pre-repair snapshot keeps earlier source recoverable without a new migration or storage dependency.
- **Alternatives:** Automatically apply provider patches (rejected; human review is retained); modify tests to suppress failures (rejected); run code locally (rejected); create a second provider SDK, debug framework, job queue or migration (unnecessary for this bounded vertical slice).
- **Consequences/limitations:** Pending patch content is client-held and can be lost on refresh; attempt metadata remains. Secret scrubbing is heuristic. The source-only policy cannot repair a bug confined to a test file. Multi-file writes are individually atomic but not transactionally atomic; the snapshot is the recovery point. No live provider, billable sandbox, target-browser or accessibility validation occurred.

## ADR-0020 — Explicit SQLite memory and chunk-indexed local knowledge

- **Status:** Implemented and locally acceptance-tested for Phase 12; live model citation quality and manual UI QA remain unverified.
- **Date:** 2026-12-20.
- **Decision:** Store only explicitly user-requested memories, grouped as preference/profile/project/fact and scoped either to the user or a project ID. Keep content in local SQLAlchemy/SQLite tables with list/search/update/delete controls. A conservative leading “remember [that] …” request is the only automatic chat-to-memory path; ordinary chat is never learned. Project retrieval must match its exact scope.
- **Document pipeline:** Accept bounded TXT/Markdown/CSV/PDF/DOCX/XLSX bytes; extract text locally, preserve line/page/paragraph/sheet-row locations, split into 1,200-character chunks with 120-character overlap, persist chunks/metadata only, and discard original bytes. Retrieval ranks keyword overlap and sends at most a few excerpts per query. Chat responses append citations derived from retrieved document IDs/source locations. Delete cascades chunks from active retrieval; reindex is re-upload based because no source copy is kept.
- **Summary/privacy:** After 30 stored messages, generate a bounded extractive local digest; later chat uses that digest plus the latest 12 turns. Private turns skip saved user/assistant messages, summary refresh, explicit memory creation and memory/document retrieval. Provider metering and separate tool approval/audit records are not erased by private mode.
- **Dependencies:** Add only pinned `pypdf==6.9.2` for PDF text extraction and lock it. Parse DOCX/XLSX XML with the Python standard library; no semantic embedding/vector dependency and no FTS5 runtime requirement. Keyword overlap is the first measured retrieval baseline; semantic retrieval is deferred until evaluation shows a material need.
- **Rationale:** Preserves single-user local-first design, explicit user control, source traceability, small bounded provider context, simple deletion semantics and no retransmission of entire documents.
- **Alternatives:** Automatic learning from every conversation (rejected for user control/privacy); store original documents (unneeded once indexing is complete and increases sensitive-data retention); send whole files each turn (rejected for context/cost); add vector DB/embedding calls before measuring keyword quality (rejected); use spreadsheet/docx libraries (not needed for bounded OOXML text extraction).
- **Limitations:** Keyword overlap is not semantic search and has not been benchmarked on a representative corpus. `.xls` and OCR/image-only PDF extraction are unsupported. Source reindex requires re-upload. Extractive summaries are heuristic. Citation locations are deterministic but candidate selection and model answer quality are not live-verified. SQLite remains unencrypted and API is local/unauthenticated. See Phase 12 report and `KNOWN_ISSUES.md`.

## ADR-0021 — Provider-bounded evidence-first web research

- **Status:** Implemented and locally acceptance-tested for Phase 13; live Tavily results remain unverified.
- **Date:** 2026-12-20.
- **Decision:** Use an application-owned `SearchProvider` protocol with the official Tavily REST Search API as the first adapter. Configure only a backend `JARVIS_TAVILY_API_KEY`; use basic search, one normalized user query, a fixed HTTPS API host, timeout/no redirects, a maximum of eight results, bounded returned text and no direct server-side fetch of result URLs. Return provider title/URL/publication date/retrieval time/relevance score and content with citations. Prioritize likely primary domains heuristically.
- **Evidence/report policy:** Produce deterministic source-evidence reports rather than an LLM-written synthesis in this phase. Show current search separately from model knowledge; flag parseable sources older than 365 days; explicitly mark unknown dates and unresolved disagreement. The UI renders excerpts as plain text. Escape report prose and validate public HTTPS citation destinations. External content never confers tool or filesystem permissions.
- **Rationale:** Meets the first web-search vertical slice with current public results and citations, avoiding arbitrary URL fetch/SSRF, unmetered synthesis calls, an additional browser/crawler runtime, and unsupported factual synthesis. Tavily is selected as a search-first provider with provider-supplied extracted content; actual service acceptance requires an authorized live test.
- **Alternatives:** Brave Search remains a viable alternative but its official key setup requires subscribing to a plan, including the free plan. Google Custom Search JSON API is unavailable to new customers and is due to be discontinued 2027-01-01. Direct HTTP scraping/Playwright is rejected in this phase because it increases SSRF, terms/access-control and browser-execution surface.
- **Dependency/configuration:** Add direct pinned `httpx==0.29.0` (already present transitively in lock data) and optional backend key setting; no migration. Missing key disables search and returns a clear status. No account, key, or billing activation is part of this code change.
- **Consequences/limitations:** Tavily gets the submitted query and performs search/page extraction under its service terms; do not submit sensitive questions without review. Live terms, entitlement, pricing, result shape, and quality remain unverified. Results are not persisted. No model synthesis or automated claim contradiction detector exists. A generic stale threshold cannot capture every subject's freshness needs. See Phase 13 report and architecture review.
- **Sources reviewed 2026-12-20:** https://docs.tavily.com/documentation/api-reference/endpoint/search · https://docs.tavily.com/documentation/api-reference/endpoint/extract · https://docs.tavily.com/documentation/api-credits · https://api.search.brave.com/app/documentation/web-search/get-started · https://api.search.brave.com/app/documentation/web-search/query · https://developers.google.com/custom-search/v1/overview.

## ADR-0022 — Browser-mediated, explicit push-to-talk voice

- **Status:** Implemented and locally automated-tested for Phase 14; target browser/device behavior remains unverified.
- **Context:** Phase 14 requires microphone selection, transcription, standard agent routing, spoken responses, interruption, visible state and deterministic release. Browser SpeechRecognition and its selected-track overload have limited support; browser recognition may use remote services. Current OpenAI speech docs also report near-term shutdown dates for existing TTS/STT model endpoints, so a new integration must not depend on those deprecated models.
- **Decision:** Use narrow `SpeechRecognitionProvider` and `SpeechSynthesisProvider` interfaces with browser Web Speech implementations. Require explicit push-to-talk and microphone permission; request on-device recognition only when browser capability reports the selected locale available; keep browser-managed recognition unchecked until a user opts in with disclosure. Use `getUserMedia` with the selected device and pass its live track to recognition. Review/confirm final transcripts before sending them through the existing standard chat stream. Use browser synthesis for optional manual/automatic response playback, with cancel/pause/resume. Keep all voice functionality client-side; add no provider credential, backend audio endpoint, dependency, wake word or persistent audio.
- **Consequences:** Text chat and policy/metering/approval paths remain unchanged. A master disable, conversation change, stop/end/error, timeout and unmount release captured tracks; sessions are bounded to one minute. Recognition/playback coverage and privacy vary by browser/OS, and some devices may not implement recognition from the selected track or on-device language packs. Browser TTS is not a JARVIS metered provider and may invoke platform services. No live vendor behavior or audio was tested.
- **Alternatives not selected:** Deprecated/near-deprecation OpenAI Audio Speech models; a paid Realtime/STT/TTS integration without user authorization and a current privacy/cost/provider review; browser default microphone recognition that cannot honor selected-device intent; always-on/wake-word capture before core support is verified.
- **References:** `PHASE_14_COMPLETION_REPORT.md`, `PHASE_14_ARCHITECTURE_REVIEW.md`, official SpeechRecognition docs and MDN Web Speech API references listed in `TECH_RESEARCH.md`.

## ADR-0024 — Local-first creative artifacts with explicitly gated image APIs

- **Status:** Implemented and locally automated-tested for Phase 15; live provider use remains disabled/unverified.
- **Date:** 2026-12-20.
- **Decision:** Render Markdown, DOCX, PPTX, XLSX, PDF, SVG chart/diagram and a bounded PNG poster locally. Add a SQLite artifact/job registry with private app-data byte storage, atomic file writes, integrity verification, bounded async tasks, and explicit download/delete API. Keep binary files outside the database.
- **Paid media boundary:** Add an optional OpenAI Images adapter for image create/edit only. Require both backend enable/key configuration and per-task UI authorization. Disclose external data transfer and possible charges. Image billing is not folded into the existing token budget ledger or presented as hard-capped. Provider failures remain failed jobs with no downloadable artifact. Keep video disabled until a reliable estimated-cost-before-confirmation flow exists.
- **Audio scope:** Do not add provider-generated audio artifacts in this phase. The Phase 14 research notes near-term lifecycle changes to the documented speech models/endpoints, so a new paid integration requires a fresh review and a currently supported API choice. Browser speech playback remains as implemented in Phase 14.
- **Dependencies/migration:** Add pinned python-docx 1.2.0, python-pptx 1.0.2, openpyxl 3.1.5, ReportLab 5.1.3, and Pillow 13.0.0; add Alembic revision `20261220_0007`. The PDF library was selected for direct local PDF generation; no media framework or queue/broker dependency was added. A uv resolution constraint holds the transitive `hyperframe` package at 6.2.0, the latest release available on the phase date.
- **Rationale:** Meets downloadable asset requirements without adding cloud services for deterministic formats or persisting raw creative prompts. Distinguishes local templates from paid external generation and uses app-managed artifact IDs rather than caller-controlled paths.
- **Alternatives:** Persist binaries in SQLite (unnecessary database growth); write direct to request-supplied file paths (unsafe); fabricate a local placeholder when image generation fails (misleading); claim hard media spend enforcement from unrelated token pricing (not defensible); implement video without cost confirmation (rejected); add audio using a provider endpoint with a near-term lifecycle change (deferred pending fresh review).
- **Consequences/limitations:** Artifacts are plaintext at rest. Async job payloads are memory-only; restart marks active jobs failed. UI/API remain local-only and unauthenticated. Office suite compatibility was not manually validated. Image terms, actual cost, output behavior and provider availability were not live-tested. Manual browser/device/accessibility QA remains outstanding.
- **Sources reviewed:** official OpenAI image-generation guide and Images generate/edit references; official OpenAI pricing page; see `TECH_RESEARCH.md` and Phase 15 report for links and local acceptance details.
