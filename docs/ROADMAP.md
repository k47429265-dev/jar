# JARVIS roadmap

This roadmap mirrors the master specification. Implement one phase at a time, satisfy that phase's acceptance criteria, update records, and stop at its boundary. Phases 00–05 are implemented within their documented scope; the Phase 03/05 live provider path and manual browser/device verification remain unverified. Stop after Phase 05; Phase 06 is not started.

| Phase | Scope | Status / gate |
|---:|---|---|
| 00 | Research and technical validation | Complete: docs and proposed baseline; no app code or live integrations |
| 01 | Foundation/reproducible backend and frontend setup | Complete on Arena Python 3.11.2 / Node 22.22.3; Python 3.14 and user's laptop unverified |
| 02 | SQLite persistence, migrations, conversation CRUD | Complete on the documented Arena runner; see Phase 02 completion report |
| 03 | One real provider adapter, normalized streaming chat, completed-response persistence | Implemented; fake-provider validated. Live call/key/entitlement unverified; no paid request made |
| 04 | Primary UI and design system | Implemented; frontend/backend regressions, typecheck, Ruff and production build pass. Manual browser/target-device QA and assistive-tech audit remain unrun |
| 05 | Typed tools, permissions and approvals | Implemented and automated-validated; see Phase 05 report. Live provider validation remains outstanding |
| 06 | Bounded durable agent runtime | Not started |
| 07 | Cost accounting and multi-model routing | Not started; additional provider only if approved/justified |
| 08 | Isolated project workspaces/file management | Not started |
| 09 | Real software generation and modification | Not started |
| 10 | Isolated cloud execution and preview | Not started; sandbox provider/billing approval required |
| 11 | Evidence-based bounded automatic debugging | Not started |
| 12 | User-controlled memory and knowledge base | Not started |
| 13 | Web research with citations | Not started |
| 14 | Push-to-talk voice | Not started; per-provider cost/privacy check |
| 15 | Documents and creative studio | Not started; paid media operations need explicit authorization |
| 16 | Scoped browser/desktop assistance | Not started; consequential actions approval-bound |
| 17 | Reminders and productivity automation | Not started; laptop-off limitation visible |
| 18 | MCP, plugins, measured multi-agent workflows | Not started; authorization still local |
| 19 | Tauri desktop packaging and measured low-resource optimization | Not started; target OS required |
| 20 | Production readiness, recovery, release | Not started; release needs user approval |

## Phase boundary policy

- No shortcut implementation of future modules or fake demonstrations.
- Research provider terms/pricing immediately before each paid or external integration phase; no service activation without user permission.
- A phase is not marked complete on code presence alone: run focused tests, full applicable validations, document manual setup/limitations, and report verifiable outcomes.
- Stop at Phase 05. Do not begin Phase 06 without an explicit separate request.
