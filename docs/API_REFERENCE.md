# API reference

**Status:** No application API exists yet.
**Target in master specification:** Versioned JSON REST API at `/api/v1`, later with typed streaming events.
**Updated:** 2026-12-20.

## Phase 01 scope

If approved, Phase 01 may add only `GET /api/v1/health` (or an equivalent documented health route agreed during implementation) to verify local backend readiness. It must not imply the persistence, chat, task, tool, memory, project, or integration endpoints below are implemented.

## Planned endpoint groups (not implemented)

- Settings / providers / models
- Conversations / messages / run events / cancellation
- Projects / files / snapshots / export / build / test / preview
- Tasks / steps / approvals / pause / resume / cancel
- Memories / documents / search
- Usage / budgets / tools / integrations

The complete proposed path list is in master specification sections 14.2–14.8. Add actual request/response schemas, auth/origin rules, error codes and streaming format when a phase implements each endpoint. Never publish placeholders as working routes.

## Planned event contract (not implemented)

Typed event envelope: unique event ID, timestamp, run ID, event type and validated payload. Event examples in the specification include `run.started`, `response.delta`, `tool.requested`, `approval.requested`, and terminal run events. Reconnection and duplicate suppression need sequence identifiers. Choose SSE for one-way chat/progress streaming unless bidirectional requirements justify WebSocket/WebRTC.

## Error contract (design target)

Each application error should have a stable code, user-readable message, request ID, retryable flag and optional safe diagnostic data. Do not expose stack traces, provider secrets or raw credentials.
