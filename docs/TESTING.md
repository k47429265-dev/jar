# Testing and quality strategy

**Status:** Strategy only. No application code, test framework configuration, test suite or CI exists.
**Updated:** 2026-12-20.

## Phase 00 checks actually completed

- Full specification read; repository inspected.
- Runner OS/tool versions collected and labeled as not representative of the user's laptop.
- SQLite 3.40.1 in the runner accepted `CREATE VIRTUAL TABLE ... USING fts5`; this probes only that runtime.
- Python release metadata / `Requires-Python`, presence of Python 3.14 wheels, and npm version / engine / peer constraints were inspected.
- No unit, integration, E2E, lint, type-check, package install, build, or provider live tests were run. No tests are claimed as passing.

## Planned validation by phase

- **01:** Clean install from lockfiles on supported Python/Node; FastAPI health response; frontend production build; frontend can reach health through proxy; basic unit/smoke tests; lint/type checks; no key needed for startup.
- **02:** Migration from empty DB; conversation/message CRUD and pagination; persistence across restart; deletion/rename; isolated temporary DB tests; transaction/error handling.
- **03:** Fake provider unit tests for stream/error/cancel normalization; authorized, explicitly permitted live integration only when user authorizes spend and configures key securely; document account/model/usage evidence.
- **05–07:** Schema rejection, unknown tool denial, scope/approval binding, audit completeness, budget arithmetic/reservations, idempotency, retries and restart recovery; deterministic tests avoid paid APIs.
- **08–11:** Workspace escape and unsafe ZIP rejection, snapshots/restore/export; actual isolated builds/tests with bounded logs; never claim an unexecuted artifact works.
- **12–20:** Privacy/delete/retrieval, cited source correctness, voice permissions, artifact file validity, desktop authorization, scheduler idempotence, sandbox cleanup, backup restore and end-to-end acceptance scenarios.

Use Pytest, Vitest/Testing Library, Ruff and an explicitly selected type checker. Use Playwright only when its browser automation phase is in scope. Keep routine unit tests on fakes and temporary data; live paid API tests must be opt-in and clearly labeled.
