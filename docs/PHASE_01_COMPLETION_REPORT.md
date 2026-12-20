# Phase 01 completion report — Foundation and Repository Setup

**Date:** 2026-12-20
**Branch:** `arena/fe383269-jar`
**Phase status:** Complete for the implemented scope in the available Arena execution environment.
**Next phase:** Phase 02 — Database and Persistence is not started. Stop here pending separate user approval.

## Executive summary

Delivered the minimal reproducible backend/frontend foundation: locked Python and npm dependencies, a local FastAPI health API, environment configuration, redacting JSON console logging, a React/Vite/TypeScript/Tailwind shell that reports actual API state, a same-origin dev proxy, loopback-only development configuration, and focused tests. Updated setup, architecture, security, testing, decision, progress and continuation documentation.

Phase 01 did **not** add a database, assistant chat, provider SDK/call, API key, tool execution, agent loop, user accounts, sandbox, or paid resource. No future-phase feature is represented as working.

## Delivered

- Root `.gitignore` excludes `.env`, virtual environments, package installations, caches, logs, SQLite files, workspace/user data and build output; `.env.example` contains non-secret local settings.
- `backend/pyproject.toml` and `backend/uv.lock` provide pinned/reproducible Python project setup; FastAPI configuration validates loopback-only HTTP CORS origins.
- `GET /api/v1/health` returns the typed status `{ "status": "ok" }` and makes no claim about unimplemented dependencies.
- Standard-library JSON logs redact common bearer and API-key patterns as defense in depth. Code avoids logging request bodies or credentials.
- `frontend/package.json` and `frontend/package-lock.json` provide a reproducible React/Vite/TypeScript/Tailwind development setup. UI health status is fetched from the real local API via relative `/api/v1/health`; error and retry states plus a UI error boundary are present.
- Both development servers bind to loopback; Vite proxies `/api` to the local backend.
- Python and frontend tests, Ruff checks/format, typecheck, production build, and an actual frontend-proxy-to-backend HTTP smoke test were executed.

## Validation results

Execution environment: Arena Debian 12 x86_64; Python 3.11.2; Node 22.22.3; npm 10.9.8. This is not confirmed to be the user's laptop.

| Validation | Result |
|---|---|
| Backend locked resolution and sync (`uv lock`; `uv sync --locked --all-groups`) | Passed |
| Backend tests (`uv run --locked pytest`) | **6 passed**, no deprecation warnings |
| Backend lint (`uv run --locked ruff check app tests`) | Passed |
| Backend format (`uv run --locked ruff format --check app tests`) | Passed; 7 files already formatted |
| Frontend lock generation and clean install (`npm install --package-lock-only ...`; `npm ci --ignore-scripts ...`) | Passed |
| Frontend tests (`npm test`) | **3 passed** in 2 test files |
| Frontend TypeScript (`npm run typecheck`) | Passed |
| Production frontend build (`npm run build`) | Passed; Vite 8.4.4, 17 modules; JS 221.96 kB (69.47 kB gzip), CSS 7.55 kB (2.52 kB gzip) |
| `.env.example` parsing / validation | Passed using Pydantic Settings from backend directory |
| Real local HTTP smoke test | Passed: Vite served `/` and proxied `/api/v1/health` to FastAPI, returning HTTP 200 and `{"status":"ok"}`; test servers were terminated |
| Markdown/local-link and whitespace checks | Passed for the required documentation set |
| `git diff --check` | Passed |

The backend tests exercise health contract, allowed/denied CORS, rejected wildcard/remote origins, secret redaction, and structured log output. Frontend tests exercise online/offline/retry behavior and error-boundary recovery. The HTTP smoke test confirms the development proxy and live backend work together.

## Runtime compatibility caveat

The backend's declared support floor is Python `>=3.11`; actual tests ran on Python 3.11.2. Python 3.14.11 installation through uv was attempted but failed because the runner could not validate the GitHub archive certificate chain (`UnknownIssuer`). TLS verification was not disabled. Thus Python 3.14 and the user's machine remain unverified. Node 22.22.3 meets the checked Vite/Vitest/jsdom engine minimum; Node 24 LTS remains the recommended baseline but was not tested here.

## Manual setup

1. Install Python 3.11+ and uv, then a supported Node.js/npm installation. Node 24 LTS is recommended; see the runtime caveat above.
2. Optionally copy `.env.example` to `.env` to adjust the local log level or frontend loopback origins; it contains no secrets.
3. Start the API from `backend/` with `uv sync --locked --all-groups` then `uv run uvicorn app.main:app --host 127.0.0.1 --port 8000`.
4. Start the UI from `frontend/` with `npm ci` then `npm run dev`; open the local URL Vite prints.
5. Verify the page reports connection, or visit `http://127.0.0.1:8000/api/v1/health` directly.

Do not expose these development servers beyond loopback. No provider credentials or paid account are needed.

## Known limitations / follow-up gates

- User's target OS, laptop hardware, browser and deployment choice remain unknown; test there before making a compatibility promise.
- Python 3.14 and Node 24 LTS are not validated in this runner.
- Logging redaction recognizes common patterns only; it is not a substitute for avoiding sensitive logs.
- There is no persistence, authentication, provider integration, assistant functionality, remote access, or data lifecycle implementation.
- Cloud account/model entitlement, live pricing behavior and sandbox services were not tested or activated.

## Approval boundary

Phase 01 is finished. Do not begin Phase 02 until the user separately approves it. The next phase may add SQLite/migrations/persistence only within its approved specification; no Phase 02 code is included here.
