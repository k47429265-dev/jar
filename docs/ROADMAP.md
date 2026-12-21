# JARVIS roadmap

This roadmap mirrors the master specification. Implement one phase at a time, satisfy its acceptance criteria, update records, and stop at its boundary. Phases 00–07 are implemented within their documented local boundaries. Phase 07's current public model/pricing metadata and local integration were reviewed; live provider behavior and manual browser/device/accessibility verification remain unverified.

| Phase | Scope | Status / gate |
|---:|---|---|
| 00 | Research and technical validation | Complete: docs and proposed baseline; no app code or live integrations |
| 01 | Foundation/reproducible backend and frontend setup | Complete on Arena Python 3.11.2 / Node 22.22.3; Python 3.14 and user's laptop unverified |
| 02 | SQLite persistence, migrations, conversation CRUD | Complete on the documented Arena runner; see Phase 02 completion report |
| 03 | One real provider adapter, normalized streaming chat, completed-response persistence | Implemented; fake-provider validated. Live call/key/entitlement unverified; no paid request made |
| 04 | Primary UI and design system | Implemented; automated validation passes. Manual browser/target-device QA and assistive-tech audit remain unrun |
| 05 | Typed tools, permissions and approvals | Implemented and automated-validated; see Phase 05 completion report. Live provider validation remains outstanding |
| 06 | Bounded durable agent runtime | Complete locally: durable SQLite task/run/step/event/checkpoint state, registry-bound plans, approval/input waits, recovery and task inspector. No live model call |
| 07 | Cost accounting and multi-model routing | Complete within local acceptance scope (67 backend tests, 16 frontend tests, migration/typecheck/build); current public pricing/model metadata reviewed. Live/paid use and manual UI/accessibility review remain unverified. Stop here and await approval |
| 08 | Isolated project workspaces/file management | Not started; wait for explicit Phase 07 approval |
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
- Phase 06 completion is recorded in [`PHASE_06_COMPLETION_REPORT.md`](PHASE_06_COMPLETION_REPORT.md). Phase 07 implementation/limitations are recorded in [`PHASE_07_COMPLETION_REPORT.md`](PHASE_07_COMPLETION_REPORT.md). Do not begin Phase 08 without explicit user approval.
