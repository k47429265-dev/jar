# Instructions for future JARVIS development sessions

1. Before coding, read the master specification (`JARVIS_Master_Architecture_and_Development_Plan.docx`), this file, `README.md`, and `docs/CURRENT_PHASE.md`, `docs/PROGRESS.md`, `docs/DECISIONS.md`, `docs/KNOWN_ISSUES.md`, and the relevant architecture/research documentation.
2. Work on **one phase only**. Verify the latest `docs/CURRENT_PHASE.md` and the user's approval before starting. Phases 00–08 are implemented within their documented local boundaries; external provider behavior and manual browser/device/accessibility QA remain unverified where reported. Stop at the currently approved phase boundary and wait for explicit approval before proceeding.
3. Preserve the specified API-first, local-first, modular-monolith architecture. Record any justified deviation in `docs/DECISIONS.md`; never silently substitute a provider or framework.
4. Verify current official documentation, supported runtime/dependency compatibility, model IDs/capabilities, data handling, and pricing immediately before using them. Record sources and the check date. A researched proposal is not an integration test.
5. Do not create accounts, enable billing, spend credits, or make paid/live provider requests without the user's explicit permission. Do not ask for secrets in chat; use backend-only configuration and `.env.example` with placeholders if a later phase requires it.
6. LLM output is untrusted input. Application code must enforce schemas, scopes, authorization, approval binding, budgets, timeouts, and retry limits. Never use the model as the security boundary. Never run untrusted generated code in the JARVIS host process.
7. Keep local inference optional and disabled by default. Optimize for a low-powered laptop: no always-running model, no premature microservices, vector database, Redis, scheduler, desktop shell, or broad dependency bundles.
8. Do not report mocked behavior as a real integration. Distinguish verified outcomes, estimates, live tests, and unverified assumptions. Never claim a test passed unless it ran successfully in this checkout.
9. Run focused tests as changes are made, then applicable full tests, type checks, lint, build, and smoke checks. Record the exact commands and actual results in `docs/PROGRESS.md` and `docs/TESTING.md`.
10. Update the required documentation and phase state on every phase: README, ARCHITECTURE, TECH_STACK, TECH_RESEARCH as needed, ROADMAP, CURRENT_PHASE, PROGRESS, DECISIONS, API_REFERENCE, SECURITY, TESTING, KNOWN_ISSUES, and CHANGELOG. Do not create empty future feature modules.
11. Keep runtime databases, personal workspaces, generated artifacts, logs, credentials, and `.env` files out of version control. Preserve existing user changes and avoid destructive repository operations.
12. Stop at the approved phase boundary and provide the specification's phase completion report, including incomplete work and manual steps.

## Verified implementation baseline (2026-12-20)

- Backend: Python `>=3.11`, uv-managed `backend/pyproject.toml` / `backend/uv.lock`, FastAPI, SQLAlchemy 2.1.10, Alembic 1.20.1, local SQLite, Pydantic schemas, transactional services, and JSON logging with best-effort redaction. Tests ran on Arena Python 3.11.2. Python 3.14.11 remains preferred but its managed installation was blocked by a GitHub TLS certificate error; no TLS bypass was used.
- Frontend: React 19.3.1, Vite 8.4.4, TypeScript 6.0.3, Tailwind CSS 4.3.5 in `frontend/`, locked by `package-lock.json`. Tests/build ran on Node 22.22.3; Node 24 LTS is still recommended and the user's machine is unknown.
- Implemented local routes include health, conversation/message persistence, whitelisted non-secret settings, provider configuration readiness, and SSE chat. The provider-neutral chat contract wraps the official OpenAI Responses adapter; API key is backend-only. A deterministic fake provider validates behavior; no live key/account/API request was used. Billing and entitlements remain unverified.
- Phase 03 supports model selection from a server-side allowlist, latest 30-turn context, `store: false`, bounded output/retry, stop/cancellation, normalized errors, and completed-only assistant persistence with available usage. Partial assistant output is not persisted.
- Phase 04 added responsive browser UI/navigation, safe preference controls, accessible dialogs, and local low-resource behavior; its historical scope did not include agent or project features.
- Phase 05–08 now provide registered tools/approvals, durable tasks, cost controls, and isolated project workspaces. Memory and later roadmap modules remain unimplemented.
- Proposed sandbox candidate only: E2B; selection/integration remains Phase 10 work, and no account or paid feature was activated.
- The available machine is an Arena execution container, **not confirmed as the user's laptop**. Do not treat its hardware/software as the target device.
