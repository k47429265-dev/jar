# Development progress

**Last updated:** 2026-12-20
**Branch:** `arena/fe383269-jar`
**Current phase:** Phase 03 implementation is offline-validated with a fake provider. Live provider access is unverified (no key configured, no live call authorized). Stop before Phase 04; separate approval is required.

## Phases 00–02

Phases 00–02 are complete within their documented scope. Their original implementation details and validation records remain in [`PHASE_01_COMPLETION_REPORT.md`](PHASE_01_COMPLETION_REPORT.md), [`PHASE_02_COMPLETION_REPORT.md`](PHASE_02_COMPLETION_REPORT.md), and [`TESTING.md`](TESTING.md).

## Phase 03 — AI Provider and Chat Engine

### Implemented

- Added provider-neutral immutable message/turn, delta, completion, usage, and normalized error contracts in `backend/app/chat.py`; included a deterministic fake provider for tests.
- Added official OpenAI SDK 3.74.1 with async Responses API streaming in an isolated adapter. `store: false`, bounded 4,096-token output, and a two-attempt maximum are used. Transient connection/timeout/5xx failures retry only before any text is emitted; cancellation and post-output failure are not retried.
- Added server-side key/config selection. `OPENAI_API_KEY` is read only by backend settings. `GET /api/v1/chat/configuration` returns readiness, model IDs and labels only; it does not return key material.
- Added normalized request schema, latest 30-message context with a 60,000-character cap, SSE start/delta/completed/error events, safe errors, and cancellation when the stream closes.
- User messages are saved before provider invocation. Assistant messages are stored only after confirmed completion, with selected model and nullable input/output tokens. Partial/incomplete assistant text is not persisted, and the UI explains that.
- Added Alembic revision `20261220_0002_chat_metadata.py` with nullable model/token usage columns; previous message rows remain valid.
- Added React chat/model selector, streamed updates, stop-generation control, Markdown/code highlighting, copy control, no-provider/loading/error state, and ref-based duplicate-submit prevention.
- Added backend fake-provider and adapter tests plus frontend streamed-chat/configuration tests. See the Phase 03 completion report for final executed commands and limits.

### Validation recorded so far

- Backend: **32 passed** (21 existing Phase 01/02 + 11 chat/provider tests); Ruff checks and format check passed.
- Frontend: **8 passed** (4 files); TypeScript typecheck and production build passed.
- OpenAI live integration: not exercised; no API key was configured and no paid/live request was made.
- Final clean locked sync, production build, isolated migration lifecycle and backup CLI passed. No real OpenAI call or live Vite-to-Uvicorn streaming smoke was run. TestClient HTTP/SSE coverage uses a fake provider.

## Validation limitations

Arena runner is Debian 12 x86_64, Python 3.11.2, Node 22.22.3/npm 10.9.8; it is not confirmed to be the user's laptop. Python 3.14.11 acquisition previously failed due an untrusted GitHub certificate chain; TLS verification was not bypassed. Node 24 and the target device remain unverified. Live provider key/account/entitlement/region/quota/network behavior and live pricing are not verified. SQLite database/backups remain unencrypted; common credential filtering is best effort. See `KNOWN_ISSUES.md`.

## Phase ledger

| Phase | Name | Status |
|---:|---|---|
| 00 | Research and Technical Validation | Complete |
| 01 | Foundation and Repository Setup | Complete on documented runner |
| 02 | Database and Persistence | Complete on documented runner |
| 03 | AI Provider and Chat Engine | Implemented and fake-provider validated; live-provider acceptance not verified without configured key/authorization |
| 04–20 | Per master specification | Not started; Phase 04 requires separate user approval |
