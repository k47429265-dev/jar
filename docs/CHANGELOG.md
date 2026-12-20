# Changelog

All notable repository changes are recorded here.

## 2026-12-20 — Phase 00 research baseline

- Read the complete master specification and documented a proposed technology stack, architecture, provider/cost/privacy baseline, hardware/runtime survey, decisions, roadmap, security/testing baseline, API design-only reference, known issues and continuation instructions.
- Updated the formerly minimal README and added AGENTS.md for future development sessions.
- No application code or package dependencies were added; no account, API key, cloud sandbox or paid operation was used.
- Phase 00 is reported complete as research/documentation, with live provider integration and user-machine compatibility explicitly unverified.

## 2026-12-20 — Phase 01 foundation

- Added a locked FastAPI/Pydantic Settings/Uvicorn backend with local health endpoint, loopback-only CORS checks and JSON log redaction.
- Added a React/Vite/TypeScript/Tailwind shell with real API health state, Vite proxy, retry state, error boundary, tests and production build.
- Added root runtime/credential exclusions and non-secret `.env.example`; updated setup and phase documentation.
- Backend tests (6), frontend tests (3), Ruff checks/format, TypeScript, Vite build and local Vite-to-FastAPI smoke test passed in the runner.
- Python 3.14.11 setup could not be validated because of an untrusted GitHub certificate chain in the runner; Python tests passed on 3.11.2. No provider, account, API key, sandbox or paid service was used.

## 2026-12-20 — Phase 02 database and persistence

- Added pinned SQLAlchemy 2.1.10/Alembic 1.20.1 dependencies and regenerated the backend lockfile.
- Added user-local SQLite setup, safe path validation, migration-managed settings/conversation/message schema, transactional repositories/services, bounded API pagination, and safe database errors.
- Added whitelisted settings and best-effort credential-like value rejection, plus local atomic SQLite backup preparation.
- Connected the existing UI to saved conversations/messages and confirmation preferences without adding AI/provider behavior.
- Backend tests (21), frontend tests (5), type/lint/format/build, empty migration upgrade/check/downgrade/re-upgrade, backup CLI, and real proxy/restart smoke test passed on the documented runner.

## 2026-12-20 — Phase 03 AI provider and chat engine

- Added pinned official OpenAI Python SDK 3.74.1 behind provider-neutral normalized contracts and a deterministic fake provider.
- Added backend-only key/model configuration, model catalog readiness endpoint, bounded conversation-aware Responses streaming, safe SSE events/errors, cancellation, pre-output transient retry, and persistence only after confirmed completion. Optional model and token usage metadata is covered by an Alembic migration.
- Added streamed chat UI, model selection, stop-generation control, Markdown/code rendering, copy controls, duplicate-submit prevention, and unconfigured/error states.
- Added fake-provider/API and frontend chat tests. Final Phase 03 regression checks recorded 32 backend and 8 frontend tests passing, plus Ruff, TypeScript, production build, migration lifecycle and isolated backup CLI. Exact commands/results are in `PHASE_03_COMPLETION_REPORT.md` and `TESTING.md`.
- No API key/account/live model request/billing/paid operation was used; live provider behavior remains unverified.
- Stop before Phase 04; it is not part of this work and requires separate approval.
