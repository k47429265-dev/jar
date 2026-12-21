# Security baseline

**Status:** Phases 01–04 implement loopback-only API binding/CORS, non-secret defaults, Git exclusions, JSON log redaction, safe errors, owner-only app-data directory/file permissions where supported, whitelisted settings, backend-only provider credentials, bounded chat context/output, and a responsive UI that never handles provider keys. These are foundation safeguards, not a complete security model.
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

## Future security validation

Future tests should prove denied actions cause no side effect; approvals cannot be replayed or widened; paths cannot escape scopes; credentials are absent from logs/bundles/artifacts; budgets and cancellation stop additional work; external prompt injection cannot change policy; and sandbox cleanup/network restrictions behave as configured. Tool/approval/sandbox controls are not implemented. Phase 03 does test key-free API responses, normalized auth errors and cancellation propagation using fakes.
