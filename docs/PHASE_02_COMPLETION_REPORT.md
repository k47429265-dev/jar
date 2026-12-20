# Phase 02 completion report — Database and Persistence

**Date:** 2026-12-20
**Branch:** `arena/fe383269-jar`
**Status:** Complete for the approved Phase 02 scope in the available Arena execution environment.
**Next phase:** Phase 03 — AI Provider and Chat Engine. It has not started and requires separate user approval.

## 1. Summary

Added local SQLite persistence for conversations, messages and a small set of non-secret application preferences. SQLAlchemy and Alembic are pinned in the backend lock. Application startup upgrades the database before serving requests. FastAPI exposes typed CRUD/pagination endpoints through Pydantic schemas; repository contracts and SQLAlchemy adapters are separated from transactional application services. The existing UI now lists, creates, opens, renames and deletes saved conversations, shows/saves messages and persists the delete-confirmation preference.

Phase 01's health endpoint, configuration, loopback setup, log redaction, shell and error boundary remain. There is no provider connection, AI-generated response, tool, agent, memory, project workspace, paid resource or credential-management system.

## 2. Files created, modified and deleted

### Created for Phase 02

- `backend/alembic.ini`
- `backend/app/api.py`
- `backend/app/backup.py`
- `backend/app/database.py`
- `backend/app/models.py`
- `backend/app/repositories.py` — repository Protocols
- `backend/app/sqlalchemy_repositories.py` — concrete SQLAlchemy adapters
- `backend/app/services.py` — service interfaces and transactional use cases
- `backend/migrations/env.py`
- `backend/migrations/versions/20261220_0001_phase02_persistence.py`
- `backend/tests/conftest.py`
- `backend/tests/test_persistence.py`
- `frontend/src/api.ts`
- `frontend/src/components/ConversationWorkspace.tsx`
- `frontend/src/components/ConversationWorkspace.test.tsx`
- `frontend/src/workspace.css`

### Modified

- Backend: `pyproject.toml`, `uv.lock`, `app/config.py`, `app/main.py`, `app/schemas.py`, and `tests/test_api.py`.
- Frontend: `src/App.tsx`, `src/App.test.tsx`, and `src/styles.css`.
- Root/docs: `.env.example`, `README.md`, `AGENTS.md`, `docs/API_REFERENCE.md`, `ARCHITECTURE.md`, `CHANGELOG.md`, `CURRENT_PHASE.md`, `DECISIONS.md`, `KNOWN_ISSUES.md`, `PROGRESS.md`, `ROADMAP.md`, `SECURITY.md`, `TECH_RESEARCH.md`, `TECH_STACK.md`, and `TESTING.md`.
- Added this report at `docs/PHASE_02_COMPLETION_REPORT.md`.

### Deleted

- None.

## 3. Database architecture and models

- **Engine:** SQLite with SQLAlchemy 2.1.10 and the built-in synchronous pysqlite driver. Sync endpoints keep DB work off FastAPI's async event loop. Every connection enables SQLite foreign keys and a 5-second busy timeout.
- **Location:** `<platform-user-data-dir>/jarvis.sqlite3`; default directories are documented in README. `JARVIS_DATA_DIR` accepts an absolute override only outside the source repository. App-data directories are created at migration/startup rather than import time. Non-SQLite URLs, SQLite URI/query options and symlink database files are rejected. POSIX DB/backup files are set to owner-only mode where supported.
- **`ApplicationSettings`:** a singleton row (`id=1`) seeded by migration. It contains only `theme` (`system`/`light`/`dark`) and `confirm_before_delete`, with `updated_at`. API/service updates whitelist those fields; there are no credential fields.
- **`Conversation`:** UUID, trimmed nonempty title (max 120 characters), created/updated UTC timestamps and an indexed updated order.
- **`Message`:** UUID, parent conversation FK, constrained `user`/`assistant` role, nonempty text (max 20,000 characters at the request boundary) and creation timestamp. An index supports per-conversation chronological paging. Parent deletion cascades to messages.
- ORM statements use SQLAlchemy expressions/parameters; application writes and settings updates run in service-owned transactions. Credentials matching common token/password/key patterns are rejected from titles/messages and request validation does not echo submitted values. This is heuristic, not a guarantee or a secret manager.

## 4. API endpoints

All paths are under `/api/v1`; full schemas and errors are in `docs/API_REFERENCE.md`.

- `GET /health`
- `POST /conversations`
- `GET /conversations?limit=&offset=`
- `GET /conversations/{conversation_id}`
- `PATCH /conversations/{conversation_id}` — rename
- `DELETE /conversations/{conversation_id}` — `204`, cascades messages
- `POST /conversations/{conversation_id}/messages`
- `GET /conversations/{conversation_id}/messages?limit=&offset=`
- `GET /settings`
- `PATCH /settings`

No endpoint contacts a model or generates an assistant response. Pagination is bounded offset paging with `has_more`. Errors return safe codes/messages rather than SQL, paths or driver details.

## 5. Migration details

- Alembic environment: `backend/migrations/`.
- Initial revision: `20261220_0001` (`20261220_0001_phase02_persistence.py`). Creates `application_settings`, `conversations`, `messages`, checks, indexes, FK cascade, and seeds the singleton preferences row.
- Startup calls Alembic `upgrade head` before serving. Manual commands from `backend/`:

  ```bash
  uv run --locked alembic upgrade head
  uv run --locked alembic current
  uv run --locked alembic check
  ```

- Empty DB upgrade, `alembic check`, downgrade to base, repeat upgrade and schema/seed inspection all passed in an isolated temporary `JARVIS_DATA_DIR`.

## 6. Backup preparation and limitations

`uv run --locked python -m app.backup` uses SQLite's online backup API, verifies the copy with `PRAGMA integrity_check`, and atomically publishes it under `<JARVIS_DATA_DIR>/backups/` with restrictive permissions where supported. It is a local unencrypted copy only. There is no retention/rotation, off-device replication, restore automation or demonstrated disaster recovery. Restore belongs to a later approved phase.

## 7. Tests and actual validation results

Execution environment: Arena Debian 12 x86_64, Python 3.11.2, Node 22.22.3, npm 10.9.8. This is not confirmed to be the user's laptop.

- `uv sync --locked --all-groups`: passed; SQLAlchemy 2.1.10/Alembic 1.20.1 resolved from committed lock.
- `uv run --locked ruff check app migrations tests`: passed.
- `uv run --locked ruff format --check app migrations tests`: passed; 18 Python files formatted.
- `uv run --locked pytest`: **21 passed**, including all Phase 01 backend tests.
- `npm ci --ignore-scripts --no-audit --no-fund`: passed clean install; 104 packages added.
- `npm test`: **5 passed** across 3 frontend test files.
- `npm run typecheck`: passed.
- `npm run build`: passed; Vite 8.4.4 emitted 19 modules, JS 230.12 kB / 71.57 kB gzip and CSS 12.35 kB / 3.62 kB gzip.
- Migration lifecycle: empty upgrade/current/check, downgrade/re-upgrade and schema inspection passed; no ungenerated operations were detected.
- Backup tests and documented backup CLI passed against temporary app data; integrity and saved content were checked.
- Real HTTP smoke test: Vite proxy + Uvicorn created conversation/message and updated settings; after stopping and restarting the backend, all values were retrieved from the same isolated SQLite DB. Processes and temp data were cleaned up.
- `git diff --check` and Markdown local-link checks passed.

The backend suite covers initialization/seed, FK/indexes/PRAGMAs/file permissions, CRUD/rename/delete/cascade, message storage/pagination, settings update/reconnect, transaction rollback, safe DB errors, credential screening, path checks and backup integrity.

## 8. Unresolved issues and manual steps

- The user's target laptop/OS is unknown. Python 3.14.11 download failed on this runner because GitHub certificate validation returned `UnknownIssuer`; TLS verification was not disabled. Python 3.14 and Node 24 LTS are unverified here.
- SQLite DB/backups are not encrypted. Protect the user account/disk and backup copies.
- Credential screening recognizes common patterns only. Do not paste secrets into conversation values.
- Backup preparation does not replace an encrypted, off-device backup/restore plan.
- Offset paging can shift if another write occurs between page requests; this low-concurrency local app does not yet use cursor pagination.
- Normal manual startup: `cd backend && uv sync --locked --all-groups && uv run uvicorn app.main:app --host 127.0.0.1 --port 8000`; from `frontend/`, `npm ci && npm run dev`. App startup migrates automatically.

## 9. Phase 01 remains functional

The original health route, CORS/origin restrictions, validated environment settings, JSON logging redaction, loopback-only development binding, Vite proxy, app shell, error boundary, backend tests and frontend tests remain in place. Phase 01 regression tests ran as part of the successful full suite.

## 10. Phase boundary confirmation

No Phase 03 or later feature was implemented: no model/provider SDK or request, AI response generation, streaming, tool registry, permission engine, agent runtime, memory/embedding, workspace/file management, voice, browser automation or paid service. **Phase 02 is complete; stop here until Phase 03 receives separate approval.**
