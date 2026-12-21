# Security baseline

**Status:** Phases 01–07 implement loopback-only API binding/CORS, non-secret defaults, Git exclusions, JSON log redaction, safe errors, owner-only app-data directory/file permissions where supported, backend-only provider credentials, bounded chat context/output, typed tools, backend scopes, exact-action approvals, minimal tool audit metadata, durable bounded task state, reconciliation of uncertain operations, and local cost/privacy gates. These are foundation safeguards, not a complete security model.
**Updated:** 2026-12-20.

Phase 02 stores ordinary conversation text/settings in an unencrypted local SQLite file; it does not create a credential store. Settings accept only `theme` and `confirm_before_delete`. Conversation title/message validation blocks common credential-like patterns and generic validation responses do not echo request values, but pattern matching cannot detect every secret format. Keep sensitive credentials out of titles/messages; use OS disk encryption and account protections. Database paths are configured only via local `JARVIS_DATA_DIR`, must be file-backed SQLite, and symlinked database files are rejected. No authentication or remote access is implemented; keep the API loopback-bound. For Arena's managed browser preview, Vite binds all interfaces and only allows localhost or `.e2b.app` hosts; this is development-only and must not be exposed to an untrusted LAN/public network.

## Non-negotiable controls from the master specification

- The model may request capabilities but cannot grant them. Deterministic backend policy owns authorization, scopes, budgets, approval rules, timeouts, retry bounds, task state and data handling.
- Validate inputs at every boundary (Pydantic/API, provider response, tool schema, paths, archive entries, file size, sandbox operation, output artifact).
- Bind every required approval to exact operation, tool, target, validated parameters, expected effect, cost where relevant, request ID and expiry. Changed consequential input requires new approval.
- Default local service to loopback; restrict origins/CORS and reject unintended cross-origin requests. Never expose backend credentials or provider API keys in the frontend.
- Keep credentials outside source control and ordinary model context, redact sensitive values from logs, and prevent export of secrets.
- Treat uploaded files, web content, model output, generated code and tool results as untrusted. Their embedded instructions cannot change policy or authorize actions.
- Scope file operations to user-approved workspaces; canonicalize and validate paths; require explicit folder grants outside managed workspaces.
- Do not run generated/untrusted code in the JARVIS backend or on the host laptop. Cloud sandbox must have isolation, bounded resources/time, controlled network, no inherited host credentials, explicit cleanup and separate preview origin.
- Enforce provider/model data classification, minimize context sent externally, show cloud processing to the user, and provide disable/stop controls.
- Use idempotency/reconciliation; never blindly replay a consequential action after ambiguous failure.

## Phase 03 provider boundary and data notice

The OpenAI key is loaded only from the backend process environment (`OPENAI_API_KEY`). The configuration route returns a readiness boolean and model IDs only. Do not place the key in browser code, frontend env, request bodies, chat content, screenshots, logs, or source control. `OPENAI_API_KEY` is not set in the checked environment and no live provider call was made.

A model call sends the newest 30 conversation turns within a 60,000-character total input budget over TLS to OpenAI, uses Responses API `store: false`, and caps generated output at 4,096 tokens. This does not mean zero retention: OpenAI's current data-controls documentation states API content is not used to train/improve models by default unless opted in, while abuse-monitoring logs may include content and are retained up to 30 days by default. ZDR/MAM require eligibility and approval. Recheck endpoint semantics, region/organization controls, current policy and pricing before live use. Never send unnecessary sensitive data. Source: https://developers.openai.com/api/docs/guides/your-data

Live key rejection, provider network behavior, entitlement and actual usage are not verified. Chat history is stored in local SQLite without encryption at rest; ordinary credential-like text is filtered heuristically, not perfectly.

Google Gemini's current pricing page says data submitted on its free tier can be used to improve Google's products. Do not route personal/private content to a free tier by default. Source: https://ai.google.dev/gemini-api/docs/pricing

## Phase 05 tool boundary and limitations

Tool requests are untrusted proposals parsed through strict Pydantic schemas and dispatched only through the central backend registry. Unknown/disabled tools fail closed. No shell, Python execution, arbitrary code, or network-fetch tool is registered. Read-only tools need no approval; local file creation requires an explicit human decision recorded against an exact tool ID and canonical validated-arguments SHA-256, expires after 30–1800 seconds (default 300), and is atomically consumed once. The model never sees an approval token. Audit rows store tool ID, action digest, risk, outcome, timestamp and a sanitized summary; raw arguments, file contents, and results are not stored.

Filesystem tools are limited to administrator-configured absolute existing directories. They accept relative paths and a conservative text extension/name allowlist, use descriptor-relative no-follow POSIX opens, cap reads at 64 KiB and creates at 32 KiB, screen common credential-like patterns, and use exclusive creation (never overwrite). File tools fail closed on platforms lacking the required POSIX path APIs (currently Windows). Project listing truthfully reports unavailable until the planned project catalog exists.

Automated tests cover schema rejection, calculator restrictions, permission denial, exact-action approval mismatch/expiry/single-use, path traversal and symlink refusal, no-overwrite, output screening, audit minimization, timeouts, provider tool dispatch, and the earlier phase regressions. Limitations remain: the local API has no authentication and must stay on the same-device loopback boundary; synchronous worker threads cannot be forcibly terminated when an asyncio timeout fires (built-in operations are bounded); the live OpenAI tool schema/entitlement path is not verified; old pending approval rows are left to expire rather than background-pruned; no live provider, real-browser/axe/screen-reader or manual target-device review was performed. See [`PHASE_05_COMPLETION_REPORT.md`](PHASE_05_COMPLETION_REPORT.md).

## Phase 06 task boundary and recovery

Task plans are untrusted proposals. Pydantic bounds and validates the plan, the runtime rejects unknown/disabled tool names, malformed arguments, repeated dependencies, cycles, and plans over 12 steps, and it re-validates/authorizes through the existing Phase 05 registry immediately before execution. Task APIs do not expose generic command execution. Every non-read-only operation remains subject to the exact-action approval service; approvals are linked to a task/step but bind to the same canonical tool/action digest and expiry as Phase 05.

The runtime writes an execution intent checkpoint before dispatch. On restart, an interrupted read-only step can resume within its attempt limit; any non-read-only step with an uncertain outcome is marked `reconciliation_required` and is not replayed. A consumed approval without a durable execution checkpoint is also reconciled. The user must explicitly inspect and report whether the effect occurred; a retry clears the previous approval and obtains a fresh approval where policy requires it. This is a user assertion/evidence, not a trusted external proof system.

Task request text, user clarifications and validated step arguments are persisted in the local SQLite database so waits/restarts are durable. This includes requested file content for the Phase 05 create-file tool. SQLite is not encrypted at rest; keep secrets out of requests, enable OS disk/account protection, and limit configured workspaces. Raw tool outputs are not stored. Progress messages and summaries receive common credential-like screening, which is heuristic, not a secret manager. The task inspector uses same-device API access and does not add authentication; do not expose the API to a LAN/public network.

Retries and loops are bounded (12 plan steps, 24 runtime iterations, at most two planning requests and two read-only attempts per step); provider calls inherit the existing adapter timeout and tools retain their registry execution deadlines. User-input waits do not expire automatically; approval requests retain the existing configured 30–1800 second TTL. The user can cancel active tasks. No cost budget/ledger is implemented in Phase 06; provider work remains subject to the existing configured model and may incur cost if a real key is enabled.

Automated Phase 06 tests use a fake planner and controlled local tools; no paid/live AI call was made. Provider strict-schema/model entitlement, true external-provider cancellation, and manual browser/device/accessibility behavior remain unverified. Task cost accounting is now added in Phase 07. See [`PHASE_06_ARCHITECTURE_REVIEW.md`](PHASE_06_ARCHITECTURE_REVIEW.md) and [`PHASE_06_COMPLETION_REPORT.md`](PHASE_06_COMPLETION_REPORT.md).

## Phase 07 provider, privacy and budget boundary

OpenAI/Gemini API keys are read only from backend environment configuration. Gemini is not exposed unless its API key and explicit paid-billing confirmation are configured; never send task/chat content through unpaid Gemini. UI metadata includes provider privacy notices, but this is not a substitute for reviewing current provider terms before sending sensitive content. Provider configuration/status endpoints never return keys.

The production usage policy seeds daily, monthly and per-task budgets at zero. Provider calls are disabled until a user explicitly saves positive local limits. Cost reservations are serialized in the one local SQLite database before calls. These limits do not cap account usage from another client, cannot guarantee final provider billing, and are not a provider-side safeguard. Requests without active supported pricing fail closed. User-entered prices have a source URL and recorded timestamp but are not independently verified. Reported token use remains an estimate; taxes, non-token/account-level charges, uncertain transport outcomes and invoice reconciliation are outside the implementation. Ambiguous requests keep the full reservation rather than being silently released.

Fallback is opt-in and only allowed for a pre-output transient failure after configured model/role/capability/price checks and matching privacy classification. No fallback occurs after streamed output. Provider schema/entitlement and all live billing/retention paths remain unverified; no live/paid calls were made. See [`PHASE_07_COMPLETION_REPORT.md`](PHASE_07_COMPLETION_REPORT.md).
