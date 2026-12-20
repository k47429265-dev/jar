# Phase 03 completion report — AI Provider and Chat Engine

**Date:** 2026-12-20
**Branch:** `arena/fe383269-jar`
**Status:** Implementation and fake-provider acceptance checks completed. Live provider acceptance remains **unverified**; no API key was configured and no live/paid call was made. Phase 04 was not started.

## Summary

Phase 03 adds a provider-neutral chat contract and an official OpenAI Responses API adapter, conversation-aware SSE chat, completed-only assistant persistence and token usage, server-only configuration, and an interactive frontend. The existing Phase 01/02 foundation, persistence and routes remain in place; a forward-only Alembic revision adds optional metadata columns.

When configured, a user-initiated chat sends up to the newest 30 conversation turns (60,000 characters total) to OpenAI, requests `store: false`, and caps output at 4,096 tokens. `store: false` does not promise zero retention; see [`SECURITY.md`](SECURITY.md). The key is backend environment-only. Incomplete assistant output is visible as an unsaved draft but is not written to SQLite.

## Acceptance status

| Requirement | Outcome |
|---|---|
| Normalized provider-neutral request/stream/completion/usage/error contracts | Implemented and exercised with fake provider |
| One official SDK provider adapter | Implemented with OpenAI Python SDK 3.74.1 / Responses API; actual network response not verified |
| Server-side key configuration and no key in API/UI/logs | Key loaded from backend `OPENAI_API_KEY`; configuration endpoint returns boolean/model catalog only; fake error/config tests pass. No real key exposure test was possible because no key exists. |
| Configurable default and allowed model choices | `JARVIS_OPENAI_MODEL`, `JARVIS_OPENAI_MODELS`; selected model allowlist tested |
| Conversation context and bounded requests | Latest 30 chronological messages and 60,000-character input budget tested; 4,096 output-token cap and `store: false` sent in adapter request |
| Streaming and cancellation | Normalized fake SSE and adapter `asyncio.CancelledError` propagation tested. Full browser-to-provider disconnect under a live network is unverified. |
| Completed response persistence and usage | Fake completed response persists assistant text, model ID and token counts; incomplete stream persists the user turn but not assistant partial text |
| Bounded retry and normalized failures | Connection establishment retries once before first delta; fake auth and missing-key/model failures normalize safely. Live invalid-key, real rate-limit, provider network and 5xx cases remain unverified. |
| Frontend model selection, Markdown/code, copy, stop, status and duplicate prevention | Implemented; fake-stream, unconfigured and partial-error UI, and duplicate-submission test pass |
| Phase 01/02 regression | Existing backend/frontend suite rerun and passes; migration/backup validations also run in isolated temporary data paths |
| Live model response, entitlement, pricing/billing behavior | **Not verified**. No key/account/live request or paid use. |
| Phase 04 or later | Not started |

## Files and architecture

- `backend/app/chat.py`: normalized chat dataclasses/protocol, OpenAI Responses adapter, fake provider, transient retry and provider error normalization.
- `backend/app/chat_api.py`: provider readiness/model catalog and POST SSE chat route.
- `backend/app/config.py`: backend-only API key and model allowlist/default configuration.
- `backend/app/schemas.py`, `services.py`, `repositories.py`, `sqlalchemy_repositories.py`, `models.py`: normalized request/response metadata and completed assistant persistence.
- `backend/migrations/versions/20261220_0002_chat_metadata.py`: optional model/input-token/output-token fields for existing message rows.
- `frontend/src/api.ts`, `ConversationWorkspace.tsx`, `MarkdownContent.tsx`, `chat.css`: normalized SSE parser, model selector, streaming UI, completion/error states, Markdown and controls.
- `backend/tests/test_chat.py`, `frontend/src/components/ConversationWorkspace.test.tsx`, and `frontend/src/components/MarkdownContent.test.tsx`: provider/API, streamed UI and Markdown safety acceptance coverage.

## Validation actually run

Runner: Debian 12 x86_64, Python 3.11.2, Node 22.22.3/npm 10.9.8. This is not confirmed to be the user's laptop.

- `uv sync --locked --all-groups`: passed.
- `uv run --locked ruff check app migrations tests`: passed.
- `uv run --locked ruff format --check app migrations tests`: passed; 22 Python files already formatted.
- `uv run --locked pytest -q`: **32 passed** (21 existing Phase 01/02 tests plus 11 Phase 03 tests).
- `npm ci --ignore-scripts --no-audit --no-fund`: passed; clean install added 185 packages.
- `npm test`: **8 passed** in 4 test files.
- `npm run typecheck`: passed.
- `npm run build`: passed; Vite 8.4.4, 382 modules; main JS 236.88 kB (73.89 kB gzip), lazy Markdown/highlighting JS 283.57 kB (84.41 kB gzip), CSS 14.29 kB and 1.06 kB.
- In a fresh `/tmp/jarvis-phase03-migration` directory: Alembic upgrade head, current=`20261220_0002 (head)`, `alembic check` (no ungenerated operations), downgrade base, and fresh upgrade head again all passed.
- In a fresh `/tmp/jarvis-phase03-backup` directory: backup CLI succeeded after database migration, producing an integrity-checked local backup. The first call before creating a database correctly stated that no database existed.
- No live OpenAI request. A live Vite proxy/Uvicorn stream smoke test was not run in Phase 03; TestClient HTTP/SSE tests use the fake provider. The earlier Phase 02 proxy/restart smoke is historical only.

Full command details are in [`TESTING.md`](TESTING.md).

## Manual steps and limitations

1. If/when approved, set a valid key only in the backend environment or ignored backend `.env`; do not send it in chat or frontend configuration.
2. Recheck provider model availability, current cost, data retention and organization controls. A model call sends the recent conversation context externally and may incur a charge.
3. Start backend and frontend per README. The UI will show provider readiness without exposing the key.
4. A real live response, invalid key, entitlement/quota behavior, rate limit, network failure, provider usage values, data-region controls and bill remain untested. No account/billing setup was performed.
5. Existing local SQLite history and backups remain unencrypted at rest; credential-like content blocking is heuristic.
6. Python 3.14, Node 24, and the user's target device remain unverified.

## Phase boundary

Phase 03 code and offline/fake-provider validations are complete. The live-provider acceptance criterion cannot be asserted without a user-configured credential and explicit authorization for any live/paid call. Stop here; Phase 04 requires separate user approval.
