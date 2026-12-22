# J.A.R.V.I.S.

An API-first, local-first personal assistant foundation. The local application owns its UI, conversation history, policy and orchestration; model generation is an optional server-side provider integration.

> **Current status:** Phases 00–08 are complete within their documented local boundaries. Phase 09 AI software development is locally complete within its documented automated acceptance scope: structured planning, bounded grouped source proposals, context selection, project instructions, before/after review, and explicit apply. Backend: 100 tests; frontend: 19 tests, typecheck, and production build pass. Live provider behavior and manual browser/accessibility review remain unverified. Generated code is not executed or claimed verified. Wait for explicit approval before Phase 10.

## Current capabilities

- FastAPI local API with health, conversation/message persistence, non-secret settings and normalized provider configuration/chat endpoints.
- SQLite persistence managed through SQLAlchemy/Alembic, including conversations, completed assistant responses, durable tasks, dated price profiles, budget policies and an auditable local usage ledger.
- Responsive React/Vite/TypeScript/Tailwind workspace with saved conversations, streaming replies, model selection, Markdown/code rendering, copy/stop controls, dark/system/light themes, safe persisted preferences, responsive navigation, accessible delete confirmation, keyboard shortcuts, and an opt-in low-resource UI mode.
- Isolated project workspaces with the specified content/snapshot/artifact layout, project explorer and search, lazy-loaded multi-tab text editor with unsaved-state indicators, file comparison, SHA-256 snapshots/rollback, and safe selected-project ZIP import/export. Large files are flagged and bounded; control metadata is excluded from ordinary exports.
- Phase 09 AI software development workflow (locally complete): analyze natural-language requirements, select among portfolio/task-manager/Python CLI/FastAPI templates, produce a structured architecture/checklist/manifest, generate bounded file groups through metered provider calls, and review before explicit apply. Users choose project context and can store project instructions; stale updates are blocked. Generated code remains unexecuted and explicitly unverified.
- Provider registry over OpenAI Responses and optional paid-confirmed Gemini-compatible adapter, with logical model roles, complexity-aware routing, explicit model selection, capability/privacy metadata and backend-only credentials. Live provider behavior remains unverified.
- Backend allowlisted tools: current date/time, constrained arithmetic, managed project listing, approved workspace listing, bounded text-file reading and no-overwrite text-file creation. Model proposals are strict-schema validated; scope checks are backend-owned; external workspace file creation needs an expiring exact-action approval. No shell, arbitrary Python or network tool exists.
- Durable task execution: Pydantic-validated plans of at most 12 dependency-ordered steps, explicit task/run states, checkpoints and progress history in SQLite, pause/resume/cancel, approval and clarification waits, bounded retries and repeated-action detection, restart recovery, and an evidence-based completion summary.
- Task inspector displays persisted tasks, current operation, completed steps, visible tool errors, approvals, clarification prompts, reconciliation and progress events. Ambiguous non-read-only effects are never retried automatically.
- Same-origin Vite `/api` proxy and local API/frontend development servers. Vite listens on all interfaces for the managed browser preview; keep the backend loopback-bound for normal local use and do not expose it to a LAN/public network.
- Bounded context/output, local UTC daily/monthly/per-task budget reservations, warning thresholds and an integrated Usage & budgets dashboard. Zero production limits fail closed until explicitly configured; local estimates are not provider-side hard caps. Partial/incomplete assistant output is not persisted.
- Common credential-like strings are blocked from conversation titles/messages; settings accept only an explicit non-secret whitelist. This is best-effort screening, not a secret manager.

Live provider credentials, entitlement, quotas, current catalog/pricing facts, actual network behavior and billed cost have not been verified. Local rate entries are recorded estimates, not independently validated quotes; local limits cannot cap provider-account charges. A live call transmits conversation context and can incur charges. Review current provider privacy/pricing and explicitly authorize before enabling live requests.

The authoritative product specification is [`JARVIS_Master_Architecture_and_Development_Plan.docx`](JARVIS_Master_Architecture_and_Development_Plan.docx). For continuity, start with [`AGENTS.md`](AGENTS.md), [`docs/CURRENT_PHASE.md`](docs/CURRENT_PHASE.md), and [`docs/PROGRESS.md`](docs/PROGRESS.md).

## Requirements

- Python 3.11 or newer (Python 3.14 remains preferred but was not validated on the runner).
- `uv` 0.14 or compatible release.
- Node.js 22.22.2 or newer satisfying Vite/Vitest engines; Node 24 LTS is recommended.
- npm from the Node.js distribution.

## Local development

1. Install Python/uv and Node.js/npm.
2. Optionally copy `.env.example` to `.env`. Set `JARVIS_DATA_DIR` if you want to override the platform's per-user local-data directory. Never point it at a shared/network folder.
3. Optional provider configuration: set `OPENAI_API_KEY` only in the backend process environment or ignored backend `.env`. Gemini additionally requires `GEMINI_API_KEY` and `JARVIS_GEMINI_PAID_BILLING_CONFIRMED=true`; do not use unpaid Gemini for JARVIS task/chat content. `JARVIS_OPENAI_MODELS` and `JARVIS_GEMINI_MODELS` are JSON allowlists. Never place credentials in frontend env files, chat messages, API requests, or source control. The frontend receives only non-secret provider/model readiness metadata. No paid request runs until positive daily, monthly and per-task budgets are saved in Usage & budgets. Review current provider privacy/pricing first.
4. Start the API from `backend/`:

   ```bash
   uv sync --locked --all-groups
   uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

   The server automatically applies committed Alembic migrations before serving requests. To initialize or upgrade explicitly from `backend/`, run `uv run alembic upgrade head`.
5. In another terminal, start the frontend:

   ```bash
   cd frontend
   npm ci
   npm run dev
   ```

6. Open the local Vite URL printed by the command (normally `http://127.0.0.1:5173`). The browser uses the same-origin `/api` proxy. Direct API health check: `http://127.0.0.1:8000/api/v1/health`.

Without a key, persisted conversations remain usable and chat displays a clear provider configuration notice. The configuration endpoint never returns secret material.

## Tools and project workspace setup

Tools default to the built-in registry allowlist. To enable file tools, set `JARVIS_APPROVED_WORKSPACES` in the backend environment to a JSON array of explicitly approved existing absolute directories (see `.env.example`); grant only the read/write permissions you intend. `JARVIS_ENABLED_TOOLS` can restrict tool IDs and `JARVIS_TOOL_APPROVAL_TTL_SECONDS` controls the 30–1800 second approval lifetime. File tools only create new files and never overwrite. The project-list tool reads the managed local project catalog. Project files are separate from administrator-approved workspace paths. Managed projects are rooted under `<JARVIS_DATA_DIR>/projects/` (or the platform default data directory), with private owner-only directories where supported. `JARVIS_PROJECT_MAX_FILE_BYTES` defaults to 262144 (valid range 1024–10485760); `JARVIS_PROJECT_MAX_ARCHIVE_BYTES` defaults to 25000000 (valid range 10240–100000000). Large files remain visible in the explorer with an editor warning; they cannot be read or edited through the editor API. Keep the backend bound to loopback; the API is not authenticated for LAN or public exposure.

## Database location and protection

Default file: `jarvis.sqlite3` under the user's application-data directory:

- Linux: `$XDG_DATA_HOME/jarvis` or `~/.local/share/jarvis`.
- macOS: `~/Library/Application Support/JARVIS`.
- Windows: `%LOCALAPPDATA%\\JARVIS`.

Override the directory with `JARVIS_DATA_DIR`. The application creates it with restrictive owner-only permissions where supported and applies owner-only mode to the database file on POSIX. SQLite storage is **not encrypted at rest**; use OS disk encryption and protect the account. The database, backups, logs, `.env`, and personal workspaces are excluded from Git. Do not expose the local backend to a LAN/public network.

## Migrations and backup preparation

From `backend/`:

```bash
uv run alembic upgrade head
uv run alembic current
uv run python -m app.backup
```

Backup preparation uses SQLite's online backup API to write an integrity-checked, atomically published copy under `<JARVIS_DATA_DIR>/backups/`. It is a local copy only; it is not encrypted, remotely replicated, retained/rotated, or proof of successful restore. Keep any backup as private as the source database. Restore automation is out of Phase 03 scope.

## Validation commands

```bash
# Backend, from backend/
uv sync --locked --all-groups
uv run --locked pytest
uv run --locked ruff check app migrations tests
uv run --locked ruff format --check app migrations tests
uv run --locked alembic upgrade head
uv run --locked alembic check

# Frontend, from frontend/
npm ci
npm test
npm run typecheck
npm run build
```

See [`docs/CURRENT_PHASE.md`](docs/CURRENT_PHASE.md), [`docs/PROGRESS.md`](docs/PROGRESS.md), [`docs/TESTING.md`](docs/TESTING.md), and [`docs/PHASE_07_COMPLETION_REPORT.md`](docs/PHASE_07_COMPLETION_REPORT.md) for current results and known limits.

## Project state

- Phase 00: Research and Technical Validation — complete.
- Phase 01: Foundation and Repository Setup — complete.
- Phase 02: Database and Persistence — complete; see [`docs/PHASE_02_COMPLETION_REPORT.md`](docs/PHASE_02_COMPLETION_REPORT.md).
- Phase 03: AI Provider and Chat Engine — implemented and offline-validated with fake provider; live OpenAI interaction unverified. See [`docs/PHASE_03_COMPLETION_REPORT.md`](docs/PHASE_03_COMPLETION_REPORT.md).
- Phase 04: User Interface and Design System — implemented; automated validations pass, manual target-device QA remains outstanding. See [`docs/PHASE_04_COMPLETION_REPORT.md`](docs/PHASE_04_COMPLETION_REPORT.md).
- Phase 05: Typed Tools, Permissions and Approvals — implemented and locally validated; live provider schema behavior and Windows file operations remain unverified. See [`docs/PHASE_05_COMPLETION_REPORT.md`](docs/PHASE_05_COMPLETION_REPORT.md).
- Phase 06: Agent Runtime and Task Planning — implemented and automated-validated with fake providers and controlled tools. Live planner schema acceptance/provider behavior and manual UI/accessibility QA remain unverified. See [`docs/PHASE_06_COMPLETION_REPORT.md`](docs/PHASE_06_COMPLETION_REPORT.md).
- Phase 07: Cost Management and Multi-Model Routing — complete within local acceptance scope; live provider/billing and manual UI validation remain outstanding. See [`docs/PHASE_07_COMPLETION_REPORT.md`](docs/PHASE_07_COMPLETION_REPORT.md).
- Phase 08: Project Workspaces and File Management — locally implemented and acceptance-tested. See [`docs/PHASE_08_COMPLETION_REPORT.md`](docs/PHASE_08_COMPLETION_REPORT.md).
- Phase 09: AI Software Development Engine — complete within the documented automated/local acceptance scope. See [`docs/PHASE_09_COMPLETION_REPORT.md`](docs/PHASE_09_COMPLETION_REPORT.md). Wait for explicit approval before Phase 10.
- Phase 10–20 — not started.
