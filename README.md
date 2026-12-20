# J.A.R.V.I.S.

An API-first, local-first personal assistant foundation. Intensive inference is reserved for later, explicitly configured cloud-provider integration; the local application owns its UI, persistence, permissions, and orchestration.

> **Current status:** Phases 00 and 01 are complete. Phase 02 adds local SQLite conversation/settings persistence. Phase 03 and later are not started. The available Arena runner is not confirmed to be the user's laptop.

## Current capabilities

- FastAPI local API with health, conversation/message CRUD, and non-secret settings endpoints.
- SQLite persistence managed through SQLAlchemy and Alembic migrations.
- React/Vite/TypeScript/Tailwind interface for saved conversations, messages, rename/delete, and delete-confirmation preference.
- Same-origin Vite `/api` proxy and loopback-only backend/frontend development servers.
- UTC timestamps, bounded pagination, transactional updates, foreign-key cascades, safe database errors, and a local SQLite backup-preparation command.
- Common credential-like strings are blocked from conversation titles/messages; settings accept only an explicit non-secret whitelist.
- No AI/provider integration, generated assistant replies, tools, project workspaces, or later-phase features.

The authoritative product specification is [`JARVIS_Master_Architecture_and_Development_Plan.docx`](JARVIS_Master_Architecture_and_Development_Plan.docx). For continuity, start with [`AGENTS.md`](AGENTS.md), [`docs/CURRENT_PHASE.md`](docs/CURRENT_PHASE.md), and [`docs/PROGRESS.md`](docs/PROGRESS.md).

## Requirements

- Python 3.11 or newer (Python 3.14 remains preferred but was not validated on the runner).
- `uv` 0.14 or compatible release.
- Node.js 22.22.2 or newer satisfying Vite/Vitest engines; Node 24 LTS is recommended.
- npm from the Node.js distribution.

## Local development

1. Install Python/uv and Node.js/npm.
2. Optionally copy `.env.example` to `.env`. Set `JARVIS_DATA_DIR` if you want to override the platform's per-user local-data directory. Never point it at a shared/network folder.
3. Start the API from `backend/`:

   ```bash
   uv sync --locked --all-groups
   uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

   The server automatically applies committed Alembic migrations before serving requests. To initialize or upgrade explicitly from `backend/`, run `uv run alembic upgrade head`.
4. In another terminal, start the frontend:

   ```bash
   cd frontend
   npm ci
   npm run dev
   ```

5. Open the local Vite URL printed by the command (normally `http://127.0.0.1:5173`). The browser uses the same-origin `/api` proxy. Direct API health check: `http://127.0.0.1:8000/api/v1/health`.

## Database location and protection

Default file: `jarvis.sqlite3` under the user's application-data directory:

- Linux: `$XDG_DATA_HOME/jarvis` or `~/.local/share/jarvis`.
- macOS: `~/Library/Application Support/JARVIS`.
- Windows: `%LOCALAPPDATA%\JARVIS`.

Override the directory with `JARVIS_DATA_DIR`. The application creates it with restrictive owner-only permissions where supported and applies owner-only mode to the database file on POSIX. SQLite storage is **not encrypted at rest**; use OS disk encryption and protect the account. The database, backups, logs, `.env`, and personal workspaces are excluded from Git. Do not expose the local backend to a LAN/public network.

## Migrations and backup preparation

From `backend/`:

```bash
uv run alembic upgrade head
uv run alembic current
uv run python -m app.backup
```

Backup preparation uses SQLite's online backup API to write an integrity-checked, atomically published copy under `<JARVIS_DATA_DIR>/backups/`. It is a local copy only; it is not encrypted, remotely replicated, retained/rotated, or proof of successful restore. Keep any backup as private as the source database. Restore automation is out of Phase 02 scope.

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

See [`docs/TESTING.md`](docs/TESTING.md) for the actual Phase 02 results and environment limitation.

## Project state

- Phase 00: Research and Technical Validation — complete.
- Phase 01: Foundation and Repository Setup — complete.
- Phase 02: Database and Persistence — implementation and validation documented in [`docs/PHASE_02_COMPLETION_REPORT.md`](docs/PHASE_02_COMPLETION_REPORT.md); do not proceed to Phase 03 without separate approval.
- See [`docs/CURRENT_PHASE.md`](docs/CURRENT_PHASE.md), [`docs/PROGRESS.md`](docs/PROGRESS.md), and [`docs/KNOWN_ISSUES.md`](docs/KNOWN_ISSUES.md) for current status and limitations.
