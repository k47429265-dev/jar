# J.A.R.V.I.S.

An API-first, local-first personal AI assistant designed for an ordinary laptop. Cloud APIs perform expensive inference; the local application is intended to own orchestration, permissions, persistence, and the user interface.

> **Project state:** Phase 00 (Research and Technical Validation) is documented. No application functionality has been implemented. Phase 01 has not started and requires the user's approval.

## Specification

The authoritative product and phase specification is [`JARVIS_Master_Architecture_and_Development_Plan.docx`](JARVIS_Master_Architecture_and_Development_Plan.docx). Read it in full before beginning a phase. Persistent agent instructions and the verified current state are in [`AGENTS.md`](AGENTS.md) and [`docs/CURRENT_PHASE.md`](docs/CURRENT_PHASE.md).

## Proposed implementation baseline

- Python 3.14.x, `uv`, FastAPI, Pydantic v2, SQLAlchemy, Alembic, SQLite.
- React + TypeScript + Vite, Tailwind CSS.
- One backend provider adapter for OpenAI's Responses API; proposed model `gpt-6-luna` for cost-sensitive initial use. Requires user-supplied provider credentials and explicit authorization before any live API call.
- A bounded custom agent loop, explicit internal tool registry, deterministic policy checks, and a modular-monolith backend.
- Cloud sandbox selection is deferred to Phase 10. E2B is a research candidate, not an activated integration.

These are research findings and proposed choices, not installed dependencies, a running application, or verified live integrations. Review [`docs/TECH_RESEARCH.md`](docs/TECH_RESEARCH.md), [`docs/TECH_STACK.md`](docs/TECH_STACK.md), and [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Package versions and pricing are time-sensitive and must be rechecked when implementing their phase.

## Development status

- Current phase: **00 — complete as a research baseline**.
- Next phase: **01 — Foundation and Repository Setup**, pending user approval.
- No secrets, API keys, cloud accounts, or paid services were created or enabled during Phase 00.
- No application code or integration tests have been run; none are claimed as passing.

See [`docs/ROADMAP.md`](docs/ROADMAP.md) and [`docs/PROGRESS.md`](docs/PROGRESS.md) for the phase ledger.
