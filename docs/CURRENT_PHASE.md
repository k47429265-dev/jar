# Current phase

**As of:** 2026-12-20
**Current phase:** Phase 02 — Database and Persistence
**Status:** Complete and validated in the available Arena execution environment.
**Next phase:** Phase 03 — AI Provider and Chat Engine
**Gate:** Stop here. Phase 03 requires separate user approval.

## Phase 02 completed milestones

- [x] Reviewed the approved Phase 02 acceptance requirements against the master plan; preserved Phase 01 health/config/logging/frontend foundation.
- [x] Added pinned SQLAlchemy 2.1.10 and Alembic 1.20.1; regenerated/validated `uv.lock`.
- [x] Configured file-backed SQLite using built-in pysqlite, per-connection foreign keys and busy timeout; local app-data location, `JARVIS_DATA_DIR` override, and safe path checks.
- [x] Added Alembic environment and initial migration for the singleton settings row, conversations and messages, with seed defaults, constraints, indexes, timestamps and message cascade.
- [x] Added SQLAlchemy models, repository Protocols/adapters, service interfaces/use cases, Pydantic request/response schemas and bounded transactional REST routes.
- [x] Added conversation/message CRUD, title handling, message and conversation pagination, settings read/update, safe database errors, and local backup preparation.
- [x] Updated the existing UI with saved-conversation list/create/open/rename/delete, confirmation preference, message timeline and local message entry; no model is called.
- [x] Added isolated temporary SQLite tests; backend/frontend, migration, backup CLI and real restart/proxy validations passed.
- [x] Updated README, architecture, decisions, security, API reference, testing, roadmap, progress, research, stack, known issues, changelog and this completion report.
- [x] Did not add any Phase 03+ feature, provider, key, paid service, or external account.

## Actual validation environment and results

- Arena execution container: Debian 12 x86_64, Python 3.11.2, Node 22.22.3/npm 10.9.8. It is not confirmed to be the user's laptop.
- Backend: **21 passed**; Ruff lint and format checks passed.
- Frontend: **5 passed**; TypeScript typecheck and production build passed.
- `uv sync --locked --all-groups` and clean `npm ci --ignore-scripts --no-audit --no-fund` passed.
- Alembic empty upgrade/current/check passed; `alembic check` found no ungenerated operations. Downgrade to base and upgrade to head again passed in an isolated temp data directory; settings seed and schema inspection passed.
- Real Vite proxy + Uvicorn smoke test passed: created a conversation, saved a message and changed settings; restarted the backend and retrieved all three from the isolated database. Both services and temporary data were cleaned up.
- Backup function/integrity test and the documented `python -m app.backup` CLI passed with an isolated data path.
- Python 3.14 and Node 24 were not validated; see `docs/TESTING.md` and `docs/KNOWN_ISSUES.md`.

## Implemented data and API boundary

- Default database: per-user app-data `jarvis.sqlite3`; optional absolute `JARVIS_DATA_DIR` override outside the repository. Application startup upgrades with Alembic before serving.
- Models: singleton non-secret `ApplicationSettings`; `Conversation`; child `Message` with FK cascade.
- Only persisted settings: `theme` (`system`, `light`, `dark`) and `confirm_before_delete` (boolean).
- API includes health, conversation create/list/detail/rename/delete, message create/list, and settings get/patch. See `docs/API_REFERENCE.md`.
- Backup is an atomic, integrity-checked local SQLite copy under `backups/`; restore automation, encryption and retention are not implemented.
- Common credential-like content is rejected from titles/messages and settings are whitelisted. This heuristic is not a credential-management system or a guarantee against every secret format.
- No AI responses, model/provider connections, task runtime, tools, memory, workspaces, or remote access.

## Phase 03 boundary

Phase 03 may add the approved provider interface and real model-generated streaming chat only after separate approval and fresh official documentation, privacy, pricing and entitlement review. No Phase 03 code has been started.
