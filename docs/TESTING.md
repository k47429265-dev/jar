# Testing and quality strategy

**Updated:** 2026-12-20. Results below are from the Arena Debian 12 container (Python 3.11.2, Node 22.22.3/npm 10.9.8), not the user's laptop. Research/provider behavior was tested only through controlled fakes; no live API calls were made.

## Phase 13 final local validation

| Command / check | Actual result |
|---|---|
| Backend `.venv/bin/ruff check app migrations tests` | Passed |
| Backend `.venv/bin/ruff format --check app migrations tests` | Passed; 59 files already formatted |
| Backend `.venv/bin/pytest -q` | **140 passed**, including 10 Phase 13 provider/API/report tests |
| Backend `.venv/bin/alembic upgrade head` and `alembic check` | Passed; no new schema operations |
| Backend `.venv/bin/python -m pip check` | Passed; no broken requirements |
| `.venv/bin/uv lock --check` | Passed; resolved 57 locked packages |
| Frontend `npm test` | **23 passed** across 9 Vitest files |
| Frontend `npm run typecheck` | Passed |
| Frontend `npm run build` | Passed; Research workspace is a lazy-loaded chunk |
| `git diff --check` | Passed |
| Live Tavily search/account/key/billing | Not performed; tests use `httpx.MockTransport` and fake provider responses |
| Manual browser/device/accessibility review | Not performed; remains outstanding |

Provider integration is configurable but live result quality, entitlement, data terms and current service behavior remain unverified. Test-generated sources are controlled fixtures, not real web evidence. See `PHASE_13_COMPLETION_REPORT.md` and `PHASE_13_ARCHITECTURE_REVIEW.md`.

## Phase 12 final local validation

| Command / check | Actual result |
|---|---|
| Backend `.venv/bin/ruff check app tests migrations` | Passed |
| Backend `.venv/bin/pytest -q` | **130 passed**, including explicit memory persistence/scope, document ingestion/search/citations/deletion, private-mode behavior and all earlier phase regressions |
| Backend `.venv/bin/alembic upgrade head` | Passed with revision `20261220_0006` at head; migration metadata and restart persistence are covered in isolated tests |
| Frontend `npm test` | **21 passed** across 8 Vitest files |
| Frontend `npm run typecheck` | Passed |
| Frontend `npm run build` | Passed; Memory workspace is a lazy-loaded chunk |
| `git diff --check` | Passed after final code/documentation edits |
| Live model/provider/cloud/paid request | Not performed; only fake providers/local parser fixtures were used |
| Manual browser/device/accessibility review | Not performed; remains outstanding |

Keyword ranking is covered by focused tests, not a representative relevance benchmark. PDF text extraction is not OCR; `.xls` is unsupported. See `PHASE_12_COMPLETION_REPORT.md` and `PHASE_12_ARCHITECTURE_REVIEW.md`.

## Phase 11 final local validation

| Command / check | Actual result |
|---|---|
| Backend `.venv/bin/ruff check app migrations tests` | Passed |
| Backend `.venv/bin/ruff format --check app migrations tests` | Passed |
| Backend `.venv/bin/python -m pytest -q` | **119 passed**, including 11 Phase 11 repair tests |
| Frontend `npm test -- --reporter=dot` | **20 passed** across 7 files |
| Frontend `npm run typecheck` | Passed |
| Frontend `npm run build` | Passed |
| Isolated SQLite migration upgrade and `alembic check` | Passed: “No new upgrade operations detected.” No schema change was introduced. |
| `git diff --check` | Passed after source and documentation edits |
| Live model/cloud repair validation | Not performed; all provider/sandbox behavior in repair tests is faked, and no paid request occurred |

New backend tests cover error classification and redaction, relevant-file selection, repair patch schema/scope, immutable tests, repeat patch and attempt limits, snapshots and restoration, API approval/project scope, and validation status. The frontend test covers review, snapshot-backed apply, a separate sandbox run and verification reporting. See `PHASE_11_COMPLETION_REPORT.md` for limitations and acceptance mapping.

## Phase 10 final local validation

| Command / check | Actual result |
|---|---|
| Backend `.venv/bin/ruff check app tests` | Passed |
| Backend `.venv/bin/ruff format --check app tests` | Passed |
| Backend `.venv/bin/python -m pytest -q` | **108 passed**, including eight execution tests for safe project synchronization, fixed Python/Node operation plans, fail-closed config, explicit approval, background fake execution/logs/exit status and cleanup |
| Frontend `npm test -- --reporter=dot` | **19 passed** across 7 files, including remote execution confirmation and completion state |
| Frontend `npm run typecheck` | Passed |
| Frontend `npm run build` | Passed; project studio remains a separate lazy-loaded chunk |
| `git diff --check` | Passed after final code and documentation edits (rerun during phase wrap-up) |
| Provider account/key/live cloud build/test/preview | Not performed; no account/service activation, credentials, paid session, or preview URL was used |

This closes only the automated/local Phase 10 scope. Fake-provider tests do not verify E2B account behavior, live runtime/package/network behavior, current billing, preview reachability, or provider cleanup. Provider/legal terms remain unreviewed and manual browser/device/accessibility QA remains outstanding. State/logs/artifacts are not durable across JARVIS restart.

## Phase 09 final local validation (previous phase)

Phase 09 evidence is recorded in `PHASE_09_COMPLETION_REPORT.md`: 100 backend tests, Ruff, 19 frontend tests, typecheck/build. No live provider call or generated-code execution occurred. Its documented local acceptance scope was verified complete before Phase 10 began.

## Phase 08 final validation (prior phase)

| Command / check | Actual result |
|---|---|
| Backend `.venv/bin/ruff check app migrations tests` | Passed: all checks passed |
| Backend `.venv/bin/ruff format --check app migrations tests` | Passed |
| Backend `.venv/bin/pytest -q` | **82 passed**, including project isolation/layout, managed CRUD/read/write, search, paths/symlinks, controlled size warnings, compare, snapshot/restore, selected-project export, safe ZIP import, API endpoints, and prior phase regressions |
| Frontend `npm test -- --reporter=dot` | **18 passed** across 6 files; includes project workspace load/edit/unsaved/save behavior |
| Frontend `npm run typecheck` | Passed |
| Frontend `npm run build` | Passed; project workspace is a lazy-loaded chunk |
| Database migrations | No Phase 08 schema changes or migration required |
| `git diff --check` | Passed after final changes |
| Live provider / paid request | **Not run**; no live or paid provider operation was performed. |
| Manual browser/device/accessibility review | Not run; manual project explorer/editor/archive/restore/keyboard/responsive/accessibility QA remains outstanding. |

Phase 08 report: [`PHASE_08_COMPLETION_REPORT.md`](PHASE_08_COMPLETION_REPORT.md). Large files have controlled warnings/errors and are excluded from editor/search/snapshot/export. The editor is not a full IDE. Phase 07's live provider/billing limitations remain documented separately.

## Phase 07 prior validation

Earlier Phase 07 validation passed with Ruff, **67 backend tests**, **16 frontend tests**, a 16-table isolated SQLite migration/Alembic check, typecheck and production build. See [`PHASE_07_COMPLETION_REPORT.md`](PHASE_07_COMPLETION_REPORT.md) for exact evidence and limitations.

## Phase 06 final validation

| Command / check | Actual result |
|---|---|
| Backend `.venv/bin/ruff check app migrations tests` | Passed: all checks passed |
| Backend `.venv/bin/ruff format --check app migrations tests` | Passed: 31 files already formatted |
| Backend `.venv/bin/pytest -q` | **53 passed**; includes task planning/runtime, bounded retries, repeated-action detection, pause/resume/cancel, approval/input waits, recovery/reconciliation, persistence and prior phase regressions. Latest recovery edits were included in this run. |
| Isolated SQLite migration upgrade and `alembic check` | Passed: upgraded to `20261220_0004 (head)`; “No new upgrade operations detected.” Temporary data directory; user's local DB untouched. |
| Frontend `npm run typecheck` | Passed |
| Frontend `npm test -- --reporter=dot` | **15 tests passed** in 5 files |
| Frontend `npm run build` | Passed |
| `git diff --check` | Passed after final code/documentation edits. |
| Live provider / paid request | **Not run.** Runtime acceptance tests use fake planning responses and controlled local tools. |
| Manual browser/device/accessibility review | Not run; no real-browser, target-device or screen-reader review was performed. |

Detailed completion and limitations: [`PHASE_06_COMPLETION_REPORT.md`](PHASE_06_COMPLETION_REPORT.md). The UI validation was run after Phase 06 UI integration; no frontend source changed afterward. Backend validation and the migration check were rerun after the final recovery edits.

## Phase 05 final validation

| Command / check | Actual result |
|---|---|
| Backend: `.venv/bin/ruff check app migrations tests` | Passed: all checks passed |
| Backend: `.venv/bin/ruff format --check app migrations tests` | Passed: all 27 Python source/migration/test files formatted |
| Backend: `.venv/bin/pytest -q` | **43 passed** (Phase 01–04 regressions plus Phase 05 tool, registry, approval, workspace, audit and fake tool-provider tests) |
| Backend: `.venv/bin/alembic upgrade head` / `.venv/bin/alembic check` | Passed using the configured local data directory: “No new upgrade operations detected.” Test fixtures use isolated temporary SQLite files. New revision `20261220_0003` adds `tool_approvals` and `tool_audit_records`. |
| Frontend: `npm test -- --run` | **13 passed** across 4 Vitest files, including tool activity/results and explicit approve controls |
| Frontend: `npm run typecheck` | Passed |
| Frontend: `npm run build` | Passed with Vite 8.4.4 |
| `git diff --check` | Passed |
| Live provider / actual paid request | **Not run**. Structured tool dispatch uses local fake providers; live model schema acceptance, provider entitlement and billing remain unverified. |
| Manual UI/device/accessibility review | Not run; existing manual target-device and screen-reader limitations remain. |

The tests cover strict schemas, unknown/disabled names, arithmetic restrictions, permission-denied workspaces, traversal/symlink rejection, sensitive text screening, size/name policy, exclusive create/no-overwrite, approval binding/expiry/one-use consumption, atomic audit digest-only persistence, execution timeout reporting, streaming structured-call parsing, and end-to-end chat dispatch. Synchronous Python worker threads cannot be forcibly stopped after timeout; file operations fail closed on platforms without race-safe POSIX descriptor support (currently Windows). No real workspace path was granted outside temporary test directories.

## Historical Phase 04 final validation

| Command / check | Actual result |
|---|---|
| `npm ci --ignore-scripts --no-audit --no-fund` | Passed: clean locked install, 211 packages |
| `npm test -- --reporter=dot` | **12 passed** in 4 Vitest files |
| `npm run typecheck` | Passed (`tsc -b --pretty false`) |
| `npm run build` | Passed with Vite 8.4.4; app JS 300.19 kB / 93.80 kB gzip; lazy Markdown/highlighting chunk 283.57 kB / 84.41 kB gzip; primary CSS 27.69 kB / 6.32 kB gzip |
| `uv run --locked pytest -q` | **32 passed** backend regression tests |
| `uv run --locked ruff check app migrations tests` | Passed: all checks passed |
| `uv run --locked ruff format --check app migrations tests` | Passed: 22 files already formatted |
| Focused responsive/accessibility/interaction checks | DOM tests exercise theme settings, destructive confirmation, keyboard shortcuts, low-resource mode and collapsing the sidebar/history. CSS/source review covers responsive breakpoints, focus, skip link, labels, reduced motion and scrollable bounded transcript. No automated real-browser/axe or manual screen-reader audit was run. |
| Vite-to-local-API preview smoke | Passed: Vite served the app at the allowed `.e2b.app` preview host and proxied `/api/v1/health` to the isolated local backend, returning `{"status":"ok"}`. Backend used a fresh temporary data directory; no provider call was made. |
| Live provider | **Not run**; no key, account, billing or paid/live request. |

## Phase 03 final validation

| Command / check | Actual result |
|---|---|
| `uv sync --locked --all-groups` | Passed with uv 0.14.0 / Python 3.11.2; lock resolved 35 packages, checked 32 installed packages |
| `uv run --locked pytest -q` | **32 passed**; includes all 21 existing Phase 01/02 tests plus 11 new provider/chat tests |
| `uv run --locked ruff check app migrations tests` | Passed: all checks passed |
| `uv run --locked ruff format --check app migrations tests` | Passed: 22 files already formatted |
| `npm ci --ignore-scripts --no-audit --no-fund` | Passed; clean frontend install added 185 packages |
| `npm test` | **8 passed** in 4 test files |
| `npm run typecheck` | Passed (`tsc -b --pretty false`) |
| `npm run build` | Passed on Vite 8.4.4; 382 modules. Main JS 236.88 kB / 73.89 kB gzip; lazy Markdown/highlighting chunk 283.57 kB / 84.41 kB gzip; CSS split into 14.29 kB and 1.06 kB. No chunk-size warning after lazy loading Markdown. |
| Isolated migration lifecycle (`JARVIS_DATA_DIR=/tmp/jarvis-phase03-migration`) | Passed: upgrade head, current=`20261220_0002 (head)`, Alembic check “No new upgrade operations detected”, downgrade base, and fresh upgrade head again |
| Backup CLI with an isolated fresh data dir | First invocation correctly returned “database does not exist yet”; after initializing migrations, `python -m app.backup` succeeded and created an integrity-checked backup under `/tmp/jarvis-phase03-backup/backups/` |
| Backend HTTP/SSE fake-provider tests | Passed within the 32 pytest suite: successful streamed completion, context, assistant persistence/usage, incomplete response, missing key, model allowlist, secret-safe errors, retry, auth normalization and cancellation |
| Frontend fake-stream interaction tests | Passed within the 8 Vitest tests: configured chat, duplicate-submit guard, incomplete/unsaved partial UI, disabled/no-key state, and preserved persistence workflows |
| Live provider / real key / paid request | **Not run**. `OPENAI_API_KEY` is absent; no provider account, billing or live request was used. |
| Real Vite-to-Uvicorn streaming smoke in this phase | Not run. Phase 03 SSE route was exercised through FastAPI TestClient with the fake provider. Earlier Phase 02 local proxy/restart smoke is historical and not counted as a Phase 03 run. |

### Backend coverage

- All prior Phase 01 and Phase 02 API, configuration, logging, persistence, migration, transaction, backup, credential-screening and database error tests rerun and pass.
- Provider contract/fake, model catalog safe fields, requested model allowlist, bounded latest-30-turn / 60,000-character context, normalized request schema and credential-like prompt rejection.
- SSE delta/completed behavior and persistence of full assistant content, model ID and usage only after confirmed completion.
- Incomplete provider stream leaves the submitted user turn but does not persist partial assistant output.
- Adapter retry before first delta, no retry after emitted text, normalized auth error without provider details, and asyncio cancellation propagation.
- No live OpenAI authentication/network/entitlement/cost behavior is covered by the fake suite.

### Frontend coverage

- Existing health/error boundary tests remain passing.
- Existing conversation persistence workflows remain passing.
- Streaming chat submission, selected model request, completion and copy control, one-request guard on duplicate submits, configured/unconfigured provider state, and partial answer marked “incomplete draft, not saved” on provider failure.
- Markdown and code rendering are lazy-loaded; raw HTML is not enabled, external image loads are replaced with text, and a focused renderer test covers both safeguards.

## Migration validation commands

Run from `backend/` against a local development database:

```bash
uv run --locked alembic upgrade head
uv run --locked alembic current
uv run --locked alembic check
```

The Phase 03 migration lifecycle above used a fresh temporary data directory, not the user's database. Tests use isolated temporary SQLite paths. Backup validation also used a temporary data directory.

## Runtime and provider limitations

Python 3.14.11 acquisition via uv previously failed because the runner did not trust the GitHub Python-build-standalone certificate chain; TLS verification was not bypassed. Python 3.14, Node 24 LTS, and the user's laptop are not verified here. There is no API key configured. Current model listing/pricing/docs are point-in-time research, not an entitlement check or guaranteed quote. API content is sent to the provider only after a key is configured and user-initiated chat occurs; `store: false` is not a zero-retention guarantee. Local SQLite and backups are not encrypted at rest.

## Later-phase validation plan

- **04, 06, 07 and 08:** implementation checks are recorded above; perform manual target-browser/device and assistive-technology verification before a broader release. Phase 07 live provider/billing and Phase 08 project UI/device/accessibility limitations remain documented.
- **08–11:** Workspace/ZIP boundaries, snapshots/restore/export; actual isolated builds/tests with bounded logs; never claim unexecuted code works.
- **10–13:** Local/fake-provider acceptance is documented for Phases 10–13. Live cloud/search/provider/account/billing tests require separate user authorization; Phase 13 search integration has not been exercised against the real provider.
- **14 (locally implemented):** Fake providers/tracks cover voice capability gating, transcript review, explicit browser-managed opt-in, playback interruption, and microphone cleanup. Real target-browser/device permissions, recognition, audio playback and accessibility checks remain outstanding; see the Phase 14 report.
- **15–20:** Later phases cover media/document artifact validity, desktop authorization, scheduling idempotence, MCP policy, sandbox cleanup, backup restore and end-to-end workflows. Phase 15 has been authorized and completed; stop before Phase 16 pending explicit approval.


## Phase 15 final local validation

| Command / check | Actual result |
|---|---|
| Backend `.venv/bin/pytest -q` | **148 passed**, including 8 Phase 15 renderer/API/provider-gate tests |
| Backend Ruff check | Passed |
| Backend Ruff format check | Passed; 63 files already formatted |
| Alembic migration `20261220_0007` | Isolated upgrade, downgrade to `20261220_0006`, re-upgrade, and Alembic check passed |
| `uv lock --project backend --check` | Passed; resolved 66 packages |
| Backend `pip check` | Passed; no broken requirements |
| Frontend `npm test -- --run` | **32 passed** across 11 files |
| Frontend `npm run typecheck` | Passed |
| Frontend `npm run build` | Passed; Creative Studio is a lazy-loaded chunk |
| `git diff --check` | Passed after final code and documentation edits |
| Live image provider/account/billing request | Not performed; image adapter is tested only via configuration/consent and fake provider failure |
| Manual browser/device/accessibility/office suite review | Not performed; remains outstanding |

Tests confirm parseable Office OOXML containers and data/formatting, PDF text content, safe formula-like strings, valid local SVG/PNG assets, image paid-operation gating and provider-failure behavior, and artifact API download/integrity/delete lifecycle. These tests do not establish compatibility in a target office application or real provider behavior.
