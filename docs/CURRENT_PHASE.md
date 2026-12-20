# Current phase

**As of:** 2026-12-20
**Current phase:** Phase 03 — AI Provider and Chat Engine
**Status:** Implemented and offline-validated with a deterministic fake provider. Live provider access remains unverified because no API key is configured and no paid/live call was authorized.
**Next phase:** Phase 04 — Primary UI and Design System
**Gate:** Stop here. Phase 04 has not started and requires separate user approval.

## Phase 03 implementation

- Added a normalized `ChatTurn`/`ChatDelta`/`ChatFinished`/`TokenUsage` provider contract, deterministic test provider, and official OpenAI Python SDK adapter using the Responses API.
- Added safe provider configuration/model catalog and conversation-aware `POST /api/v1/conversations/{id}/chat` SSE endpoint. API key stays in backend environment; the configuration response contains only a boolean readiness state, model IDs, and text/streaming capability metadata.
- Streaming sends up to 30 latest turns within a 60,000-character context budget, sends `store: false`, caps output at 4,096 tokens, supports cancellation, normalizes provider failures, and retries only bounded transient pre-output failures.
- User turns are saved before provider invocation. Assistant text is saved with model ID and available token counts only after a confirmed completed response. Incomplete/failed/cancelled assistant text remains an unsaved provisional draft; the UI labels that state.
- Added model selection, streamed chat, stop control, Markdown/code rendering, copy buttons, duplicate-submit guard, and configuration/loading/error states. Provider key is never sent to the browser.
- Added migration `20261220_0002` for optional assistant model and usage metadata. Existing Phase 01/02 features and migrations remain intact.
- Added fake-provider/backend and UI tests. No Phase 04 feature has been started.

## Validation performed for Phase 03

- Backend: **32 passed** with Ruff lint and format checks passing (includes the 21 existing Phase 01/02 tests and 11 new chat/provider tests).
- Frontend: **8 passed** in 4 test files; TypeScript typecheck and production build passed.
- Live OpenAI API request: **not run**. The runner has no `OPENAI_API_KEY`; no account, billing, credential, or live network request was used.
- Clean locked sync, frontend production build, Alembic upgrade/check/downgrade/re-upgrade, and backup CLI were run successfully with isolated data paths. The real OpenAI provider and full live Vite-to-Uvicorn stream were not tested; TestClient HTTP/SSE fake-provider coverage passed.

## Manual local setup (optional, not performed here)

Set `OPENAI_API_KEY` only in the backend process environment or ignored backend-side `.env`. Optional `JARVIS_OPENAI_MODEL` and JSON `JARVIS_OPENAI_MODELS` select the default and allowed model IDs. Start backend and frontend as described in README; the chat configuration endpoint reports whether a non-empty key is present without returning it. Live model calls can incur provider charges and send prompt/history data externally; review current terms/prices and authorize before testing.

## Phase boundary

The project is now at the Phase 03 boundary. Do not start Phase 04 until separately approved. See [`PHASE_03_COMPLETION_REPORT.md`](PHASE_03_COMPLETION_REPORT.md), [`PROGRESS.md`](PROGRESS.md), [`TESTING.md`](TESTING.md), and [`KNOWN_ISSUES.md`](KNOWN_ISSUES.md).
