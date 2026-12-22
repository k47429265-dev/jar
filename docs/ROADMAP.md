# JARVIS roadmap

This roadmap mirrors the master specification. Implement one phase at a time, satisfy its acceptance criteria, update records, and stop at its boundary. Phases 00–09 are complete within their documented local scopes. Live provider/billing behavior, generated-output quality and manual browser/device/accessibility QA remain unverified.

| Phase | Scope | Status / gate |
|---:|---|---|
| 00 | Research and technical validation | Complete: docs and proposed baseline |
| 01 | Foundation/reproducible backend and frontend setup | Complete on Arena Python 3.11.2 / Node 22.22.3; user's laptop remains unverified |
| 02 | SQLite persistence, migrations, conversation CRUD | Complete; see Phase 02 report |
| 03 | Provider adapter, normalized streaming chat, completed-response persistence | Implemented; fake-provider validated; live call/key/entitlement unverified |
| 04 | Primary UI and design system | Implemented; automated checks pass; manual browser/device/accessibility review unrun |
| 05 | Typed tools, permissions and approvals | Implemented and automated-validated; live provider schema behavior and Windows filesystem operations unverified |
| 06 | Bounded durable agent runtime | Complete locally with fake providers/controlled tools; live model behavior unverified |
| 07 | Cost accounting and multi-model routing | Complete within local acceptance scope (67 backend, 16 frontend tests before Phase 08); provider/billing and manual UI limits remain |
| 08 | Project workspaces and file management | Complete within local acceptance scope (manual UI/device/accessibility QA remains) |
| 09 | AI software development engine | Complete within automated/local acceptance scope (100 backend tests, 19 frontend tests); live-provider output quality and manual UI QA remain unverified |
| 10 | Isolated cloud execution and preview | Not started; sandbox provider/billing approval required |
| 11 | Evidence-based bounded automatic debugging | Not started |
| 12 | User-controlled memory and knowledge base | Not started |
| 13 | Web research with citations | Not started |
| 14 | Push-to-talk voice | Not started; per-provider cost/privacy check |
| 15 | Documents and creative studio | Not started; paid media operations need explicit authorization |
| 16 | Scoped browser/desktop assistance | Not started; consequential actions approval-bound |
| 17 | Reminders and productivity automation | Not started; laptop-off limitation visible |
| 18 | MCP, plugins, measured multi-agent workflows | Not started; authorization remains local |
| 19 | Tauri desktop packaging and measured low-resource optimization | Not started; target OS required |
| 20 | Production readiness, recovery, release | Not started; release needs user approval |

## Phase boundary policy

- No shortcut implementation of future modules or fake demonstrations.
- Research provider terms/pricing immediately before each paid or external integration phase; no service activation without user permission.
- A phase is not marked complete on code presence alone: run focused tests, full applicable validations, document manual setup/limitations, and report verifiable outcomes.
- Phase 08 outcomes and limitations are recorded in [`PHASE_08_COMPLETION_REPORT.md`](PHASE_08_COMPLETION_REPORT.md) and [`PHASE_08_ARCHITECTURE_REVIEW.md`](PHASE_08_ARCHITECTURE_REVIEW.md). Phase 09's local scope is complete; do not begin Phase 10 without explicit approval after its completion report.
