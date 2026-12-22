# Phase 13 architecture review — Web Research with Citations

## Decision summary

Use Tavily's official Search API behind a minimal application-owned `SearchProvider` protocol. Keep one fixed outbound API host, backend-only key configuration, low-depth bounded search, provider-supplied extracted text, and deterministic evidence reporting. Do not add search history persistence, arbitrary URL fetching, an LLM summarization pass, or browser automation in this phase.

Tavily was selected over Brave Web Search for the first adapter because its current official materials describe a search-first API with extracted content for AI applications, a documented free tier, and an extraction API, matching this phase's evidence-only use without an additional crawler. Brave's official API also offers real web search but requires a subscription even to use its free plan. Google's Custom Search JSON API is not available to new customers and is scheduled for discontinuation on 2027-01-01, so it was not selected. These are documentation comparisons, not an account/terms audit or live test; the links and research date are recorded in `TECH_RESEARCH.md`.

## Data and trust flow

1. Browser sends one bounded research question to the versioned local API.
2. Backend normalizes whitespace and sends it to Tavily's fixed HTTPS search endpoint with basic depth, max eight results, raw-content inclusion, and no generated answer.
3. Adapter validates the response, filters non-public/non-HTTPS destinations, bounds title/text/URL, deduplicates by normalized URL, and heuristically prioritizes selected official domains.
4. API returns only source metadata/text plus retrieval timestamp and deterministic Markdown report. The browser renders source text as plain text and links externally with `noopener noreferrer`; report download does not persist it to server storage.

Search result content, titles, publication metadata, and URLs are untrusted provider data. They cannot add tool permissions, cause code execution, or change model/policy settings. Provider content is escaped in Markdown prose; links are only created for normalized public HTTPS URLs. The JARVIS backend does not fetch URLs from the response, preventing arbitrary URL fetch/SSRF from this integration. Tavily receives the search question and source URL processing under its own service terms; do not send private information unless reviewed and authorized.

## Limits and failure behavior

- Search input is one question, maximum 500 characters. There are no model-generated query expansions or additional search loops.
- Provider request timeout is 20 seconds. Requests do not follow redirects. Results are capped at eight; individual text excerpts at 12,000 characters for API transport and 1,800 characters per report finding.
- Transport/API/schema failures are surfaced as a stable generic status, not raw exception/body data. A missing credential is a visible `503`; provider retrieval failures produce a visible failure and an empty-source report rather than fabricated evidence.
- Publication dates are passed through as provider metadata. ISO-like dates older than 365 days are marked stale, recent dates are marked current by this heuristic, and missing/unparseable dates are marked unknown/unassessed. This does not establish accuracy or freshness of the source itself.
- Conflicting claims are not automatically resolved. The report states this limitation and links all evidence. No model synthesis is performed, so no unsupported generated answer is presented as an answer.
- Search output/report is request-local and not persisted. Backend SQLite schema remains unchanged.

## Cost, authorization, and provider boundary

Tavily search requires a separately configured key. The feature is disabled until `JARVIS_TAVILY_API_KEY` is present; the key remains a backend `SecretStr`. Basic search is selected rather than advanced search; no subscription, account, or billing operation is performed by JARVIS. A live API call was not authorized/performed during implementation. Provider pricing and free-tier limits are not guaranteed by this code and must be rechecked before live use.

`httpx==0.29.0` is the single new direct runtime dependency. This is the existing locked version already available transitively and is the Phase 13-specified HTTP client. No extraction library, database migration, model provider call, or system browser dependency was added.

## Review outcome

Automated local acceptance is complete for source validation, metadata, citation report, stale marking, failure visibility, key secrecy, and controlled multi-source response behavior. Live actual-search acceptance, provider entitlement/data-handling, manual browser/accessibility QA, and real source relevance remain explicitly unverified. See `PHASE_13_COMPLETION_REPORT.md` and `KNOWN_ISSUES.md`.
