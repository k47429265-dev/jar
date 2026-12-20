# Proposed technology stack

**Snapshot checked:** 2026-12-20
**Status:** Phase 00 proposal; no dependencies installed. Recheck versions, resolve, and lock in the phase that first implements each area.

## Primary runtime matrix

| Layer | Proposed baseline | Version evidence / policy | Notes |
|---|---|---|---|
| Backend runtime | CPython 3.14.11; support Python `>=3.14,<3.15` initially | Python 3.14.11 is a current maintenance release; dependencies below declare compatible Python ranges; uv lists 3.14 Tier 1 | Prefer stable 3.14 branch over newly released 3.15 until all runtime dependencies are tested. Do not require a GPU or local model. |
| Python environment/dependencies | `uv` 0.14.0, `pyproject.toml`, `uv.lock` | uv docs call lockfile exact and cross-platform | One consistent manager; never hand-edit lock. |
| API | FastAPI 0.168.3; Uvicorn 0.58.0 | Current PyPI metadata requires Python >=3.11 | Avoid optional server extras that pull in unneeded deploy services; include only what is actually used. |
| Schemas/config | Pydantic 2.14.4; pydantic-settings 2.16.4 | Python >=3.10/3.11; FastAPI v2 guidance | Pydantic v2 only. |
| Persistence | SQLite + SQLAlchemy 2.1.10 + Alembic 1.20.1 | Current SQLAlchemy SQLite support covers pysqlite/aiosqlite | Start with built-in `sqlite3` through SQLAlchemy; add aiosqlite 0.22.1 only if async database I/O is justified. FTS5 availability checked at runtime. |
| Provider HTTP / initial provider | Official OpenAI Python SDK 3.74.1; HTTPX 0.29.0 only where direct async HTTP is needed | SDK requires Python >=3.10; use Responses API, not provider calls scattered through business code | Proposed `gpt-6-luna`; key remains backend-only; no live test yet. Avoid a second routing SDK or LiteLLM for MVP. |
| Backend quality | pytest 9.2.0; Ruff 0.17.8 | Current PyPI metadata | Add type checker after comparing support and setup in Phase 01; strict annotations and CI checks remain required. |
| Frontend runtime | Node.js 24 LTS; npm from official Node distribution | Vite 8 and plugin React require Node ^20.19 or >=22.12; Vitest 5 supports Node 24 | Current workspace is Node 22.22.3, which meets the checked minimum but is not the target user's machine. |
| UI / bundling | React + React DOM 19.3.1; Vite 8.4.4; `@vitejs/plugin-react` 6.3.1 | npm registry peer/engine metadata checked | Vite 8 plugin peer constraint verified. |
| Frontend types / styling | TypeScript 6.0.3; Tailwind CSS 4.3.5 + `@tailwindcss/vite` 4.3.5 | Tailwind Vite peer supports Vite 5–8; TypeScript 6 official docs reviewed | TypeScript 7.x exists in registry but not selected until official docs/support mature. |
| Frontend tests | Vitest 5.1.2; Testing Library React 16.3.3; Playwright 1.66.1 (later E2E phase) | Vitest peer supports Vite 8/Node 24; Testing Library supports React 19 | Install browser binaries only when E2E tests are in scope. |
| MCP | Official Python MCP SDK v2 line, defer to Phase 18 | Current SDK docs require Python >=3.11 and describe v2 as stable; it is a major-breaking revision | No package in foundation; re-verify protocol and SDK at integration phase. |
| Sandbox | No commitment; E2B candidate for Phase 10 | Firecracker microVMs and usage-based billing described in official docs | Do not create an account or add SDK until user authorizes the cloud execution phase. |

## Later-phase candidates (do not install now)

- Phase 04: React Router, TanStack Query, Lucide, shadcn/ui building blocks, React Markdown. Add per feature, not as an all-at-once dependency bundle.
- Phase 08: CodeMirror as default lightweight editor; compare lazy-loaded Monaco only after measuring bundle/memory cost.
- Phase 12: SQLite FTS5 first; no embedding provider or vector extension before measured retrieval need and approved spend.
- Phase 14: browser push-to-talk and cloud speech adapters after current provider/privacy/pricing verification.
- Phase 15: install only the relevant artifact libraries (python-docx, python-pptx, openpyxl, a chosen PDF library, Pillow) when document/media phase begins.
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
