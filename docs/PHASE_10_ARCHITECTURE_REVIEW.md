# Phase 10 architecture review — Cloud sandbox and software execution

**Date:** 2026-12-20 UTC
**Branch:** `arena/fe383269-jar`
**Decision:** Accept the implementation for automated/local acceptance only. Real cloud execution, provider-account behavior, and preview exposure are not verified; no provider account or paid/live operation was used.

## Phase 09 completion verification and phase authorization

The previous phase is complete within its documented automated/local scope: structured planning and source generation, project-context/instruction controls, preview-before-write, explicit apply, stale-base conflicts, and truthful `not_executed` / `not_verified` results. Its latest recorded local evidence is **100 backend tests**, Ruff checks/format, **19 frontend tests**, TypeScript typecheck, and a production build. The report is `PHASE_09_COMPLETION_REPORT.md`. The current user instruction authorized Phase 10 after this verification; the older Phase 09 stop note is historical and is superseded for this turn only.

## Architecture decision

Use the official E2B Python SDK behind `SandboxProvider`; do not couple routes or project services to provider SDK types. Pin `e2b==2.68.0` and commit the regenerated `uv.lock`. E2B is selected as the initial adapter because its SDK exposes sandbox lifecycle, bounded timeout, file upload, command outcomes, public per-port preview URLs, network filtering, and explicit cleanup in the Python integration already used by this backend. Daytona was reviewed as a viable alternative; E2B remains replaceable through the provider protocol.

The provider adapter is **fail-closed**. `JARVIS_SANDBOX_ENABLED` defaults false; the provider identifier and server-only `E2B_API_KEY` are mandatory; `JARVIS_SANDBOX_MAX_RUN_USD` defaults to zero and must be configured at or above the current conservative 10-minute estimate before a run is accepted. No UI setting returns the key. The estimated ceiling is not a provider-side spend cap, invoice quote, or durable daily budget.

## Execution boundary

- Runtime/operation values are enums; callers and models cannot submit shell commands. A local fixed operation plan defines supported Python/Node build, test, and preview behavior.
- The only upload source is the existing project ZIP exporter; the service revalidates its archive, file count, per-file and total sizes, relative paths, and permitted roots (`source/`, `tests/`, `documentation/`). It excludes `project.json`, snapshots, artifacts, project summary, hidden/credential-like files, unrelated workspaces and all host files.
- E2B receives no JARVIS environment variables or application/provider secrets. Sandboxes are isolated from the JARVIS backend process. Runtime-created package/build/test code is explicitly user-approved, untrusted code executed only in the provider environment.
- Python execution uses the configured requirements manifest and compile/test commands. Node execution requires `package.json` and `package-lock.json`; npm lifecycle scripts are disabled during install, and build/test scripts run only after a separate operation confirmation. Tests require an actual pytest test file or declared npm `test` script.
- Outbound network is denied except package registry hosts needed for install. E2B’s documentation notes its domain filtering has DNS/shared-endpoint caveats; this is a restriction, not a claim of perfect egress prevention. The base sandbox is provider-default size (published base template: 2 vCPU / 512 MiB) with a 600-second timeout. One execution is allowed at a time.
- SDK stdout/stderr callbacks retain at most 64 KB per command before the API stores bounded aggregate logs. Actual exit status is captured, including nonzero SDK command outcomes.
- Node build output is collected only from the fixed `source/dist` location, capped at 10 MB. It is exposed as a downloadable gzip archive while the local service remains alive.
- Preview operation is disabled unless `JARVIS_SANDBOX_PREVIEW_ENABLED=true`. Preview creation explicitly requests public sandbox traffic only when that setting is enabled; preview links are public bearer-like URLs and are displayed with a warning/expiry. Non-preview sandboxes request private traffic. Localhost-only services are not exposed. Preview environments expire at 10 minutes and are explicitly destroyed.
- Build/test sandboxes are explicitly destroyed in `finally`; provider-side 10-minute timeout is the fallback if cleanup cannot be confirmed. Jobs execute through async background tasks/worker threads so API requests do not synchronously wait for builds.

## Residual gaps and gates

- No E2B key, account, live request, billable session, preview URL, or cloud build was created. The live acceptance criteria (“supported project builds in cloud”, real dependency-install behavior, real preview reachability, provider-side cleanup) remain **unverified** and require separate user authorization for account/service activation and any possible charges. No acceptance claim is made for those operations.
- Run state/logs/artifacts are held in the current backend process, capped to five recent jobs and 10-minute expiry; jobs cannot resume and status is not durable across JARVIS restart. Provider timeout is the external orphan-cleanup fallback. Add durable execution records/artifact retention only after measuring the requirement and choosing a disk quota.
- E2B’s current data-processing/retention terms, DPA/subprocessors, workspace defaults, regional availability, account entitlement and invoice handling have not been reviewed or verified. No sensitive project should be uploaded before the operator reviews current terms.
- The provider’s public URL is intentionally disabled by default. If enabled, anyone with the preview URL may access the project preview until expiry; do not include credentials or personal data in preview files.
- Cost is an estimate derived from public E2B default base-template rates checked 2026-12-20 and a maximum 10-minute runtime. Provider pricing, plan subscription/credit, minimums, network or other charges may differ; this local threshold is not a hard billing control and there is no account-level spend cap.
- Full live cross-runtime tests, provider outage/restart/cancel behavior, target-browser preview review, manual accessibility/device QA, and user-device setup remain outstanding.

## Acceptance assessment

| Requirement | Local implementation/evidence | Live result |
|---|---|---|
| Provider-neutral abstraction | Protocol plus E2B adapter; fake provider tests | Not live-verified |
| Sandbox creation and cleanup/expiration | E2B create/kill with fixed timeout; fake tests verify cleanup | Not live-verified |
| Project file synchronization | Exporter plus second allowlist/size/path validation | No provider upload performed |
| Supported runtimes and controlled operations | Fixed Python/Node operation tables; lockfile/test-manifest validation | No cloud runtime smoke test |
| Bounded logs and truthful failures | 64 KB capture callbacks, exit codes and error status | Fake provider tested; SDK/provider behavior not live-verified |
| Resource/time limits and cost estimates | E2B default profile, 600-second timeout, max one active run, fail-closed configured per-run estimate | Estimate only; not a provider hard cap |
| Status monitoring and JARVIS responsiveness | Async accepted job + status/log polling; frontend polling test | No timed live build |
| Preview and artifact download | Opt-in public preview endpoint/UI and capped Node `source/dist` archive | No public preview or artifact created |
| No primary backend secrets | No env propagation; SDK key used only by backend client; only filtered project archive uploaded | No live sandbox inspection |
| Failed execution reporting | Nonzero exits and provider/setup errors map to visible status/logs | Fake tests only |

## Decision

Phase 10 code and local automated acceptance are complete **within the limits above**. Do not start Phase 11 until the user reviews this report and explicitly approves. Account setup, service activation, live sandbox tests, or paid use are separate and remain unauthorized.
