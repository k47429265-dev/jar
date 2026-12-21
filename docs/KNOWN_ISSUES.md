# Known issues and unresolved questions

**Last checked:** 2026-12-20. These are known boundaries, not reported runtime bugs.

1. **Target hardware unknown.** Inspected specs are from an Arena execution container, not the user's laptop. Need target OS, CPU/RAM/free disk, browser and deployment preference before promising compatibility or desktop packaging.
2. **Phases 00–04 only.** Health, local persistence/preferences, streaming chat through a provider-neutral contract, and the responsive UI/design system are implemented. Provider behavior is validated only with fakes; live access is not verified. Manual target-device/browser, axe and assistive-technology UI audits remain outstanding. Tools, tasks, memory, files/workspaces and later capabilities are not implemented.
3. **Python 3.14 not executed here.** Dependencies and tests ran on Python 3.11.2; `uv python install 3.14.11` failed because the runner did not trust the GitHub certificate chain. TLS verification was not bypassed. Python 3.14 remains preferred but unverified here.
4. **Node differs from preferred baseline.** Frontend dependencies/build were tested on Node 22.22.3, meeting checked Vite/Vitest/jsdom engines. Node 24 LTS is recommended but not tested here.
5. **SQLite data is unencrypted at rest.** The default per-user directory and POSIX database file are owner-only where the filesystem supports permissions, but this is not encryption. Protect the OS account/disk. Backups are unencrypted local copies.
6. **Backup is preparation only.** The online SQLite backup API creates a local integrity-checked, atomically published copy. There is no retention/rotation, remote copy, automated restore, or demonstrated disaster recovery. Do not treat this as a complete backup policy.
7. **Credential screening is heuristic.** Common key/token/password assignment patterns, provider token prefixes, AWS access-key patterns, bearer tokens and PEM private-key headers are blocked from conversation title/message inputs; settings use an explicit non-secret allowlist. It cannot identify every credential format. Never paste secrets into conversations.
8. **No user authentication/session or remote access.** The API binds to loopback and CORS remains loopback-only. Vite is configured to bind all interfaces for the managed browser preview; treat it as a development server only and do not expose either service to an untrusted LAN/public network.
9. **Only offset pagination is available.** Bounds and ordering are deterministic, but a concurrent change between page requests can shift offsets. The current single-user local app minimizes, but does not eliminate, that edge case.
10. **Live provider access not verified.** `gpt-6-luna`, Responses streaming and current published prices were found in official docs, but no key/account/quota/region/API request was used. The local integration is exercised only by fake-provider tests. `OPENAI_API_KEY` is absent. A live test requires explicit authorization; never request a key in chat.
11. **Budget not chosen.** Master-spec USD amounts are examples, not configured limits. Do not make paid requests without user agreement.
12. **Provider data retention is not zero by default.** Phase 03 requests `store: false`, but OpenAI abuse-monitoring retention may still apply. Recheck endpoint-specific controls, retention and ZDR eligibility before live use; `store: false` is not a zero-retention guarantee.
13. **Sandbox not selected.** E2B is an evaluation candidate only. Recheck prices, network restrictions, DPA/subprocessors, retention, preview isolation and cleanup before Phase 10. No account/service activation occurred.
14. **FTS5 and cross-platform runtime remain unverified on the target laptop.** FTS5 is not used in Phase 02; check it at runtime in the future phase that adds search.
15. **No durable execution/agent controls yet.** Permission engine, agent tasks, audit/event stream, cost accounting, and cross-device data protection are later phases.

Resolve each item only in the relevant approved phase. Do not silently convert unknowns into assumptions.
