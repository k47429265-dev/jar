# Phase 13 — Web Research with Citations

**Status:** Implemented and locally automated-validated. Provider/network acceptance remains pending an explicitly authorized live Tavily request.
**Date:** 2026-12-20 UTC
**Branch:** `arena/fe383269-jar`

## Scope delivered

- Added a provider-neutral `SearchProvider` contract and a real Tavily REST adapter using the fixed HTTPS endpoint `https://api.tavily.com/search`. The key is backend-only configuration (`JARVIS_TAVILY_API_KEY`, stored as `SecretStr`); no credential is returned to the UI.
- Added bounded question normalization (1–500 non-whitespace characters), basic-depth search, a maximum of eight results, request timeout, and no redirects. Search result URLs are validated as public HTTPS destinations; sources are deduplicated and likely primary sources (`.gov`, `.edu`, `.int`, selected official domains) are ranked ahead of other results.
- Collects title, original URL, provider publication date where available, retrieval timestamp, provider relevance score, and bounded public page text (`raw_content`, falling back to result content). The backend does not fetch arbitrary user- or provider-supplied URLs itself; page extraction is supplied by Tavily's search response.
- Returns visible status and retrieval failures. When no key exists, the API returns a clear `503 research_not_configured`; provider failures appear in the response, UI, and report without leaking exception details or inventing results.
- Added citation links and source metadata in the Research workspace, an evidence-first Markdown report with numbered source links, and a Download Markdown report action. Reports distinguish current web results from model knowledge, warn that source accuracy is not independently verified, disclose missing/unassessed publication dates, flag parseable dates older than 365 days as stale, and state that conflicting claims are not automatically resolved.
- Treats result content as untrusted text: it is displayed as text, escaped in report prose, and never interpreted as authorization or executable instructions. No model synthesis or separate model call is made; report findings are the bounded evidence excerpts themselves.
- Added a lazy-loaded research screen with query input, provider readiness state, evidence list, source links, freshness labels, retrieval-failure notice, and local Markdown download.
- No database migration or account activation was needed. Added direct pinned `httpx==0.29.0` use as the specified HTTP client; the version was already present in the lockfile transitively.

## Acceptance review

| Master-spec criterion | Outcome |
| --- | --- |
| Web research uses actual external search results | Real Tavily HTTP adapter is implemented and mocked at the transport boundary. **A live external search was not run**, because no account/key was configured or authorized; real-provider acceptance remains pending. |
| Citations link to collected sources | Implemented and tested with controlled multi-source provider results. |
| Source retrieval failures are visible | Implemented for unconfigured, network, timeout, HTTP, and invalid-response cases; verified locally with controlled failures. |
| Stale information is not silently presented as current | Parseable publication dates older than 365 days receive a stale label; missing/unparseable dates are explicitly marked unassessed. This is a heuristic, not a universal freshness guarantee. |
| External website instructions cannot grant permissions | Result text is not passed to tools or interpreted as instructions; text and Markdown output are escaped. Permission policy is unchanged. |
| Produce a cited report from multiple sources | Implemented and verified with a two-source controlled test; live source diversity was not verified. |

## Validation

- Backend complete suite: **140 pytest tests passed** (130 baseline plus 10 Phase 13 tests); Ruff check and formatting passed; Alembic upgrade/check passed with no new migration required.
- Frontend complete suite: **23 Vitest tests passed** in 9 files; TypeScript typecheck and production build passed. The research panel is emitted as a separate lazy chunk.
- Dependency lock check: `.venv/bin/uv lock --check` passed (`Resolved 57 packages in 1ms`). `httpx==0.29.0` was already present transitively and is now listed as a direct pinned dependency.
- `git diff --check` passed at final review.
- Tests use controlled fake results, `httpx.MockTransport`, or a fake adapter. **No live Tavily request, API account/key setup, billing activation, paid operation, or external website fetch was performed.**
- Manual browser, accessibility, and target-device QA remains outstanding. The frontend tests do not claim those checks.

## Remaining limitations

- Live Tavily entitlement, actual response shape/quality, provider plan/terms, rate limits, regional availability, extraction quality, and source diversity remain unverified until an explicitly authorized live test.
- Tavily requires a separately provisioned API key. The application does not create an account or configure a subscription. Provider terms/pricing may change; no service was enabled here.
- Research results and reports are returned to the current browser request and are not persisted. Users should download a report if they need a local copy.
- No LLM-generated synthesis, claim-level contradiction detector, or automatic fact verification was introduced. Claims are not inferred beyond the source excerpts; discrepancies remain visibly unresolved. Stale threshold (365 days) is a generic heuristic and may be unsuitable for fast-changing domains.
- Result URL filtering requires HTTPS and rejects literal non-global IPs/local hostnames. Some otherwise legitimate HTTP-only or unusual domain results may be omitted.
- Provider-returned text is length-bounded, but it may still be misleading, adversarial, copyrighted, or inaccurate. Verify important claims at the cited source.
- Manual visual/responsive/keyboard/screen-reader QA remains open.

## Approval boundary

Phase 13 local implementation and controlled-provider acceptance are complete. Stop here and wait for explicit user approval before Phase 14. A live search test requires a user-configured Tavily key and explicit authorization; no account activation or billing is implied by this implementation.
