# Proposed technology stack

**Snapshot checked:** 2026-12-20
**Status:** Phases 01–13 implemented within documented local boundaries, with E2B, pypdf, and HTTPX pinned in the backend lock. Python 3.11.2 / Node 22.22.3 runner verified; recheck upstream releases before upgrades. Live provider behavior and manual UI/device review remain unverified.

## Primary runtime matrix

| Layer | Proposed baseline | Version evidence / policy | Notes |
|---|---|---|---|
| Backend runtime | Python `>=3.11`; preferred target remains CPython 3.14.x | Phase 01 dependencies declare Python >=3.11; Phase 01 ran successfully on the available Python 3.11.2 runtime | Python 3.14.11 is preferred from the Phase 00 release review, but its managed download was blocked by a TLS certificate failure in this runner. Python 3.14 itself has not been built/tested here. Do not require a GPU or local model. |
| Python environment/dependencies | `uv` 0.14.0, `pyproject.toml`, `uv.lock` | uv docs call lockfile exact and cross-platform | One consistent manager; never hand-edit lock. |
| API | FastAPI 0.168.3; Uvicorn 0.58.0 | Current PyPI metadata requires Python >=3.11 | Avoid optional server extras that pull in unneeded deploy services; include only what is actually used. |
| Schemas/config | Pydantic 2.14.4; pydantic-settings 2.16.4 | Python >=3.10/3.11; FastAPI v2 guidance | Pydantic v2 only. |
| Persistence | SQLite + SQLAlchemy 2.1.10 + Alembic 1.20.1 | Pinned and installed for Phase 02; Python >=3.11 metadata checked; SQLAlchemy SQLite dialect and Alembic migration docs reviewed | Uses built-in pysqlite, SQLAlchemy 2.x ORM, foreign-key PRAGMA per connection, bounded busy wait, and synchronous request handlers. Alembic owns schema changes. No aiosqlite or second database. FTS5 remains a later-phase runtime gate. |
| PDF text extraction | `pypdf==6.9.2` (added Phase 12) | Pinned in `backend/pyproject.toml` / `uv.lock`; local page text extraction only | No OCR; uploaded PDFs are not retained. |
| Provider adapter | Official OpenAI Python SDK 3.74.1 | Pinned in `backend/pyproject.toml` / `uv.lock`; AsyncOpenAI Responses stream lives behind a provider-neutral contract; tests use a deterministic fake | Configurable server-side model allowlist defaults to `gpt-6-luna`; `store: false`; 4,096 output tokens; bounded retry only before output; live key/account/request not verified. No second routing SDK. |
| Web search provider | Tavily Search API + `httpx==0.29.0` | Direct runtime pin; provider-neutral search contract and controlled HTTP transport tests | Optional backend-only key `JARVIS_TAVILY_API_KEY`; disabled by default; basic search, bounded responses, no arbitrary source URL fetch. Live service acceptance not verified. |
| Backend quality | pytest 9.2.0; Ruff 0.17.8; Starlette TestClient via `httpx2` 2.18.1 | Current PyPI metadata; current Starlette emits a deprecation warning for its legacy `httpx` test-client transport and directs users to `httpx2` | `httpx2` is a test-only dependency, not a provider transport. Add a type checker after comparing support and setup; strict annotations remain required. |
| Frontend runtime | Node.js 24 LTS; npm from official Node distribution | Vite 8 and plugin React require Node ^20.19 or >=22.12; Vitest 5 supports Node 24 | Current workspace is Node 22.22.3, which meets the checked minimum but is not the target user's machine. |
| UI / bundling | React + React DOM 19.3.1; Vite 8.4.4; `@vitejs/plugin-react` 6.3.1 | npm registry peer/engine metadata checked | Vite 8 plugin peer constraint verified. |
| Frontend types / styling | TypeScript 6.0.3; Tailwind CSS 4.3.5 + `@tailwindcss/vite` 4.3.5 | Tailwind Vite peer supports Vite 5–8; TypeScript 6 official docs reviewed | TypeScript 7.x exists in registry but not selected until official docs/support mature. |
| Frontend content rendering | React Markdown 10.1.0, rehype-highlight 7.0.2, highlight.js 11.13.0 | Locked in npm package lock; default Markdown renderer does not enable raw HTML | Assistant Markdown and code blocks are rendered safely with copy controls; avoid enabling raw HTML or unsafe plugins. |
| Frontend tests | Vitest 5.1.2; Testing Library React 16.3.3; Playwright 1.66.1 (later E2E phase) | Vitest peer supports Vite 8/Node 24; Testing Library supports React 19 | Install browser binaries only when E2E tests are in scope. |
| MCP | Official Python MCP SDK v2 line, defer to Phase 18 | Current SDK docs require Python >=3.11 and describe v2 as stable; it is a major-breaking revision | No package in foundation; re-verify protocol and SDK at integration phase. |
| Sandbox | E2B Python SDK `e2b==2.68.0`, behind `SandboxProvider`; Phase 10 implementation selected | Official SDK metadata requires Python >=3.11; lifecycle, filesystem, commands, network and preview docs reviewed 2026-12-20 | Adapter and lock are implemented, but disabled by default. No account/key/paid operation; actual provider terms, privacy, billing and live acceptance remain unverified. See Phase 10 report/setup. |

## Phase 04 frontend additions

- Added Lucide React 1.94.0 and Radix Alert Dialog 1.2.6 for icons and accessible destructive confirmation. CSS design tokens and existing typed API state handle the single-screen workspace; React Router/TanStack Query were not added as unused abstractions. No generated shadcn/ui component library was needed; Radix is used as an accessible primitive.

## Later-phase candidates (do not install now)

- Phase 08: implemented a built-in lazy-loaded monospaced editor without a new dependency. Revisit CodeMirror only if syntax-aware editing becomes a validated requirement; Monaco remains deferred pending measured bundle/memory need.
- Phase 12: implemented a local token-overlap baseline; add FTS5, embeddings, or vector extension only if representative evaluation shows a material gap and privacy/cost review approves.
- Phase 14: browser-native push-to-talk, on-device-by-default recognition and browser speech playback; limited support and privacy behavior documented. Backend/provider-backed speech adapters remain deferred pending fresh review and user authorization.
- Phase 15: pinned python-docx, python-pptx, openpyxl, ReportLab, and Pillow support local renderers. Video and provider-generated audio are deferred; see the Phase 15 report.
- Phase 16: Playwright/OS adapters only for approved, scoped operations.
- Phase 17: scheduler only after persistence/idempotency foundations; laptop-off schedule limitation must be explicit.
- Phase 19: evaluate Tauri against the actual target machine/WebView before packaging.

## Pinning policy

1. Recheck official release notes, security notices, Python `Requires-Python`, npm `engines` and peer dependencies before adding a dependency.
2. Use project-compatible bounded constraints in manifests; lock exact resolved versions (`uv.lock`, `package-lock.json`).
3. Resolve on an available supported runtime (Python 3.14 and Node 24), run clean install, tests, lint/type checks, and build before claiming compatibility.
4. Update one dependency family at a time with regression tests. Do not use floating unbounded production dependencies.
5. Do not add a library simply because it is listed as a future option in the master specification.

## Official references

- Python: https://www.python.org/downloads/release/python-31411/ · https://docs.python.org/3/
- FastAPI: https://fastapi.tiangolo.com/ · Pydantic: https://docs.pydantic.dev/
- SQLAlchemy: https://docs.sqlalchemy.org/ · Alembic: https://alembic.sqlalchemy.org/
- SQLite FTS5: https://www.sqlite.org/fts5.html · uv: https://docs.astral.sh/uv/
- OpenAI SDK/API: https://developers.openai.com/api/docs/libraries · https://developers.openai.com/api/docs/models
- Node.js: https://nodejs.org/en/about/previous-releases
- React: https://react.dev/ · Vite: https://vite.dev/ · TypeScript: https://www.typescriptlang.org/docs/
- Tailwind: https://tailwindcss.com/docs · Vitest: https://vitest.dev/ · Testing Library: https://testing-library.com/docs/react-testing-library/intro/
- MCP Python SDK: https://py.sdk.modelcontextprotocol.io/
- E2B: https://docs.e2b.dev/ · Daytona: https://www.daytona.io/docs/

Version values are point-in-time research, not a lockfile or warranty. The version choices and limits are explained in `TECH_RESEARCH.md` and `DECISIONS.md`.
