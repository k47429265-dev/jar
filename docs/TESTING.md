# Testing and quality strategy

**Updated:** 2026-12-20. Results below reflect actual Phase 02 execution in the Arena Debian 12 container, not the user's laptop.

## Phase 02 commands and actual results

| Command / check | Result |
|---|---|
| `uv add 'sqlalchemy==2.1.10' 'alembic==1.20.1'` | Passed; exact pins resolved/installed and `backend/uv.lock` regenerated |
| `uv sync --locked --all-groups` | Passed on Python 3.11.2; checked locked environment |
| `uv run --locked ruff check app migrations tests` | Passed |
| `uv run --locked ruff format --check app migrations tests` | Passed; all 18 Python files formatted |
| `uv run --locked pytest` | **21 passed**; includes the six Phase 01 backend tests and Phase 02 API, migration, model, transaction, persistence, safety and backup tests |
| `npm ci --ignore-scripts --no-audit --no-fund` | Passed as a clean frontend install; 104 packages added |
| `npm test` | **5 passed** in 3 test files, including Phase 01 shell/error-boundary coverage and Phase 02 conversation UI workflows |
| `npm run typecheck` | Passed (`tsc -b --pretty false`) |
| `npm run build` | Passed; Vite 8.4.4 emitted 19 modules, JS 230.12 kB / 71.57 kB gzip, CSS 12.35 kB / 3.62 kB gzip |
| Migration lifecycle in an isolated `JARVIS_DATA_DIR` | Passed: `alembic upgrade head`, `alembic current` = `20261220_0001 (head)`, `alembic check` = “No new upgrade operations detected”, `alembic downgrade base`, repeat upgrade, schema inspection and seeded settings verification |
| Backup CLI in an isolated data directory | Passed: `uv run --locked python -m app.backup` created an integrity-checked backup beneath `backups/` |
| Real HTTP Vite proxy/restart smoke | Passed: live Vite proxied to Uvicorn; created conversation/message, changed setting, stopped/restarted backend and retrieved all persisted values from the same isolated SQLite file. Services and temporary data were cleaned up. |
| Markdown/local links and `git diff --check` | Passed |

### Backend coverage

- Retained Phase 01 health response, allowed/denied CORS and origin validation tests, logging redaction and JSON formatter tests.
- Empty-file migration, Alembic version/table/settings seed, FK cascade/indexes, SQLite PRAGMA configuration and POSIX database permissions.
- Conversation create/list/detail/rename/delete; cascade delete; message create/list/role/content persistence; UTC metadata; list/message pagination bounds and `has_more`.
- Reopened database after dispose/reconnect and verified conversation, message and settings survival.
- Settings default/update/persistence and rejection of unsupported credential fields.
- Rejection of credential-like titles/messages without echo/storage.
- Transaction rollback for failed conversation and settings changes.
- Safe `503` database error without internal file/path details.
- Backup file integrity/content/private mode; SQLite-only and non-symlink path validation.

### Frontend coverage

- Existing health status, retry/error handling and React error boundary remain covered.
- Persistence workflow test covers opening a stored transcript, creating a conversation, saving a local message, renaming, and confirming deletion.
- Settings UI test covers persisting the delete-confirmation preference.
- The UI explicitly indicates no AI/model is called and does not fabricate assistant replies.

## Migration validation commands

Run from `backend/` against a local development database:

```bash
uv run --locked alembic upgrade head
uv run --locked alembic current
uv run --locked alembic check
```

For tests, each pytest database uses a unique temporary file path. Migration upgrade/downgrade/re-upgrade CLI validation used a fresh temporary `JARVIS_DATA_DIR`; no repository or user database was used.

## Runtime limitation

The runner has Python 3.11.2 and Node 22.22.3. The project declares Python >=3.11 and tests ran on 3.11.2. Python 3.14.11 acquisition via uv failed because the runner could not validate the GitHub certificate chain; TLS verification was not disabled. Python 3.14, Node 24 LTS, and the user's laptop are not validated here.

## Phase 00 checks retained

- Full master specification read; repository and runner inspected.
- SQLite FTS5 capability probe passed on runner SQLite 3.40.1 only; Phase 02 does not use FTS5.
- Package versions/peer constraints checked before dependency selection.
- No provider integration, API call, account, sandbox or paid service was used.

## Later-phase validation plan

- **03:** Fake provider tests for stream/error/cancel; optional explicitly authorized live provider test, separately labeled and bounded.
- **05–07:** Schema rejection, permission/approval binding, audit, budget reservations, idempotency, retries and restart recovery. Routine tests use fakes.
- **08–11:** Workspace/ZIP boundaries, snapshots/restore/export; actual isolated builds/tests with bounded logs; never claim unexecuted code works.
- **12–20:** Memory/privacy/delete/retrieval, citations, voice permissions, artifact validity, desktop authorization, scheduling idempotence, sandbox cleanup, backup restore and end-to-end workflows.
