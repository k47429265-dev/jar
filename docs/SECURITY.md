# Security baseline

**Status:** Design requirements only; no application security controls exist yet.
**Updated:** 2026-12-20.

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

## Provider-specific finding (not a security guarantee)

OpenAI's current API data-controls page states API content is not used to train/improve models by default unless an account opts in; abuse-monitoring logs can include content and are retained up to 30 days by default. ZDR/MAM require eligibility and prior approval. Responses application-state behavior must be verified for the selected endpoint and `store` option. Review the live policy before Phase 03; do not send private or unnecessary data. Source: https://developers.openai.com/api/docs/guides/your-data

Google Gemini's current pricing page says data submitted on its free tier can be used to improve Google's products. Do not route personal/private content to a free tier by default. Source: https://ai.google.dev/gemini-api/docs/pricing

## Future security validation

Tests should prove denied actions cause no side effect; approvals cannot be replayed or widened; paths cannot escape scopes; credentials are absent from logs/bundles/artifacts; budgets and cancellation stop additional work; external prompt injection cannot change policy; and sandbox cleanup/network restrictions behave as configured. No such tests have been written or run yet.
