# Phase 05 completion report — Typed Tools, Permissions and Approvals

**Date:** 2026-12-20
**Branch:** `arena/fe383269-jar`
**Base:** Phase 04 merge commit `94ccb05509f828f3ed0c8a4116240d7d3a69754f`
**Status:** Implemented and automated-validated; no live/paid provider call. Stop after Phase 05.

## Scope delivered

### Tool registry and schemas

`backend/app/tools.py` adds a central registry of typed tool definitions with strict Pydantic input/output models, JSON Schema discovery, enabled-tool filtering, stable names, risk labels, declared permissions, bounded arguments, execution deadlines, and safe summaries/results. Unknown/disabled tools and malformed JSON/schema requests fail closed. The model can only request registry functions; no arbitrary shell, Python execution, network fetch, or filesystem path outside configured roots is exposed.

Built-in tools:

- `current_datetime`: local aware time, timezone and UTC offset.
- `calculator`: bounded basic arithmetic AST only; no imports, names, calls, indexing or arbitrary code.
- `project_list`: returns an explicit unavailable state and no project entries while the planned project catalog does not exist.
- `workspace_list`: IDs, display names and configured scopes, not local root paths.
- `workspace_read_file`: selected UTF-8 text files under a readable configured root; traversal, hidden/unsafe names, unsupported extensions, symlinks, non-regular files, oversized files and common credential-like content are rejected.
- `workspace_create_file`: limited UTF-8 text create under a writable configured root; user confirmation required; exclusive create prevents overwrites; bounded size and credential-like content checks apply.

Configured roots use `JARVIS_APPROVED_WORKSPACES` (JSON), enablement uses `JARVIS_ENABLED_TOOLS`, and approval lifetime uses `JARVIS_TOOL_APPROVAL_TTL_SECONDS`. See `.env.example` and `README.md`. Only existing absolute directories may be configured; do not grant broad roots such as the home directory or filesystem root.

### Permission, approval and audit

`backend/app/tool_permissions.py` persists exact-action approvals and minimal audit metadata. Read-only built-ins do not require confirmation. Limited file creation requires a human decision. Approval records bind the registered tool name and SHA-256 of canonical validated arguments, expire in 30–1800 seconds (default 300), and are atomically consumed once. The chat model never decides or receives authority to approve. Approval API records a decision only; the active server-side chat flow revalidates, consumes, then dispatches.

Migration `20261220_0003` adds `tool_approvals` and `tool_audit_records`. Audit rows store only tool ID, action digest, risk, outcome, sanitized summary and timestamp—no raw arguments, file contents or tool results. Outputs are output-model validated and common credential-like values are withheld before returning to model/UI.

### Chat/UI integration

The OpenAI Responses adapter now parses structured function-call items and streams text deltas. The chat route exposes only generated registry schemas, dispatches calls through server-owned validation/authorization, limits model/tool cycles to six turns, forwards safe activity/results/errors, and persists an assistant response only after final provider completion. Limited-write calls raise a `tool_approval` SSE event and wait for approval or expiry. Frontend chat shows tool activity/results/errors plus approve/reject controls.

The existing text stream contract and Phase 01–04 behavior remain tested. No live provider call was made. Mocked SDK stream events and fake-provider tool dispatch validate the local integration only.

## Validation performed

- Backend: **43 passed** via `pytest -q`.
- Backend lint/format: `ruff check app migrations tests` and `ruff format --check app migrations tests` passed.
- Database: Alembic upgraded to head; `alembic check` reported “No new upgrade operations detected.”
- Frontend: **13 passed** across 4 Vitest files; TypeScript typecheck passed; Vite production build passed.
- `git diff --check` passed.
- Regression coverage includes existing Phases 01–04 tests plus typed registry, calculator restrictions, traversal/symlink refusal, unauthorized workspace denial, no overwrite, exact-action/expiry/one-use approval, audit minimization, timeout reporting, mocked provider function-call parsing, safe chat dispatch and UI approval interaction.

## Limitations and non-claims

- No OpenAI key/account/network request, live tool-schema acceptance, model capability, entitlement, billing, or cost was validated.
- Project listing does not integrate the planned project system; it truthfully reports unavailable. Configured filesystem roots are not project workspaces and no project/workspace CRUD was added.
- Safe filesystem operations require POSIX descriptor-relative/no-follow support and fail closed on Windows. Windows-native race-safe handle support is future work.
- `asyncio` timeout bounds the API result but cannot forcibly terminate a synchronous worker thread already blocked in an OS call. Built-in tools are bounded; network-mounted workspace roots are discouraged.
- The API remains unauthenticated and must remain same-device/loopback-only. Approval controls are not safe to expose to LAN/public clients.
- Approval records expire but are not background-pruned. No durable task state, resumability, cost ledger, budget reservation, request IDs, or restart recovery exists.
- No real-browser/axe/screen-reader/manual device audit was performed; prior Phase 04 manual review remains outstanding.

## Phase boundary

Phase 05 is complete within this report. Do not begin Phase 06 unless separately requested. See [`CURRENT_PHASE.md`](CURRENT_PHASE.md), [`TESTING.md`](TESTING.md), [`SECURITY.md`](SECURITY.md), and [`ROADMAP.md`](ROADMAP.md).
