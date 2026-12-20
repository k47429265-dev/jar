# Known issues and unresolved questions

**Last checked:** 2026-12-20. These are known boundaries, not reported runtime bugs.

1. **Target hardware unknown.** Inspected specs are from an Arena execution container, not the user's laptop. Need target OS, CPU/RAM/free disk, browser and deployment preference before promising compatibility or desktop packaging.
2. **No product code exists.** Health endpoint, UI, persistence, provider, task engine and all planned features are not implemented.
3. **Dependency set not installed or resolved.** Version metadata and peer ranges were checked; no clean lockfile/install/build/test was run. Recheck stable releases and test on Python 3.14/Node 24 in Phase 01.
4. **Provider access not verified.** `gpt-6-luna`, Responses API streaming/tool calling, and published prices were found in official docs, but no key/account/quota/region/API request is available. Live integration remains unverified and must be authorized.
5. **Budget not chosen.** Example USD amounts in the master specification are examples only. Do not configure a paid budget or send paid requests without user agreement.
6. **Provider data retention is not zero by default.** OpenAI abuse-monitoring logs can retain customer content for up to 30 days; ZDR/MAM require approval. Minimize context and recheck endpoint-specific `store` semantics.
7. **Sandbox not selected.** E2B is an evaluation candidate only. Prices, free credits, network restrictions, DPA/subprocessors, retention, preview settings and cleanup need fresh review before Phase 10. No account/service activation occurred.
8. **SQLite FTS5 only verified in this runner.** The target OS's SQLite build must be checked at runtime and provide a fallback if unavailable.
9. **No test outcomes beyond environment probes.** There are no app tests/build/type checks. None are described as passed.
10. **Cost estimates exclude real-world extras.** Tool-loop context/schema tokens, retries, reasoning, caching, media, taxes, exchange, sandbox disk, and changing prices can increase actual expenditure.
11. **No durable execution/backups yet.** These are future acceptance criteria, not current capabilities.

Resolve each item only in the relevant approved phase. Do not silently convert unknowns into assumptions.
