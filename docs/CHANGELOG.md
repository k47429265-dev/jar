# Changelog

All notable repository changes are recorded here.

## 2026-12-20 — Phase 00 research baseline

- Read the complete master specification and documented a proposed technology stack, architecture, provider/model choice, privacy and pricing findings, hardware/runtime survey, decisions, roadmap, security/testing baseline, API design-only reference, known issues and continuation instructions.
- Updated the formerly minimal README and added AGENTS.md for future development sessions.
- No application code or package dependencies were added; no account, API key, cloud sandbox or paid service was activated.
- Phase 00 is reported complete as research/documentation, with live provider integration and user-machine compatibility explicitly unverified. Phase 01 was then approved separately.

## 2026-12-20 — Phase 01 foundation

- Added a locked FastAPI/Pydantic Settings/Uvicorn backend with local health endpoint, loopback-only CORS checks and JSON log redaction.
- Added a React/Vite/TypeScript/Tailwind shell with real API health state, Vite proxy, retry state, error boundary, tests and production build.
- Added root runtime/credential exclusions and non-secret `.env.example`; updated setup and phase documentation.
- Backend tests (6), frontend tests (3), Ruff checks/format, TypeScript, Vite build and local Vite-to-FastAPI smoke test passed in the runner.
- Python 3.14.11 setup could not be validated because of an untrusted GitHub certificate chain in the runner; Python tests passed on 3.11.2. No provider, account, API key, sandbox or paid service was used.
- Phase 02 was then explicitly approved; no Phase 02 code is included in that milestone.

## 2026-12-20 — Phase 02 database and persistence

- Added pinned SQLAlchemy 2.1.10/Alembic 1.20.1 dependencies and regenerated the backend lockfile.
- Added user-local SQLite setup, safe path validation, migration-managed settings/conversation/message schema, transactional repositories/services, bounded API pagination, and safe database errors.
- Added whitelisted settings and best-effort credential-like value rejection, plus local atomic SQLite backup preparation.
- Connected the existing UI to saved conversations/messages and confirmation preferences without adding AI/provider behavior.
- Backend tests (21), frontend tests (5), type/lint/format/build, empty migration upgrade/check/downgrade/re-upgrade, backup CLI, and real proxy/restart smoke test passed on the documented runner.
- Phase 03 and later remain unstarted and require separate approval.
