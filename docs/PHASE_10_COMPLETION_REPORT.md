# Phase 10 completion report — Cloud Sandbox and Software Execution

**Date:** 2026-12-20 UTC
**Branch:** `arena/fe383269-jar`
**Status:** Complete within automated/local acceptance scope; cloud-provider acceptance remains unverified.
**Prior phase:** Phase 09 completion verified from its report/test evidence before Phase 10 work.
**Scope boundary:** No account/service activation, provider key, live sandbox operation, paid request, or preview URL was authorized or used.

## Objective

Run generated and managed project applications remotely without executing untrusted code in the JARVIS backend process; support controlled build/test/preview operations with file scope, time, network, log, cost-estimate and cleanup bounds.

## Delivered

### Provider and runtime boundary

- Added `backend/app/project_execution.py`, defining provider-neutral `SandboxProvider` and `Sandbox` protocols plus an E2B adapter. Routes/services do not call SDK classes directly.
- Added exact `e2b==2.68.0` production dependency and regenerated `backend/uv.lock` using `uv 0.14.0`. The dependency supports the repository's declared Python `>=3.11`; this checkout resolved/installed it on the available Python 3.11 runner.
- Supported runtimes: Python and Node.js. Supported operations are build, test and web preview. Commands are selected from fixed runtime/operation tables; request payloads cannot contain shell commands.
- Python build/test requires `source/requirements.txt`; test requires at least one file under `tests/`. Node execution requires `source/package.json` and `source/package-lock.json`; build/test scripts must be declared. Dependency installation uses `npm ci --ignore-scripts` to disable npm lifecycle hooks; build/test scripts still run as explicitly approved untrusted code in the isolated environment.

### Project synchronization and isolation

- Project files are taken only from `ProjectService.export_zip`, then rechecked against archive path/root, count and size bounds before upload. Only eligible files under `source/`, `tests/`, and `documentation/` are synchronized; `project_summary.md`, project control metadata, snapshots, artifacts, hidden/credential-like files, unrelated local workspaces and host files are excluded.
- Execution upload caps: 250 entries, 2 MB per file, 10 MB total. The existing project exporter enforces its own stronger source-file/path/credential restrictions first.
- JARVIS provider/model keys are used only by the backend-side E2B SDK and are not included in sandbox `envs` or project files. Generated programs never execute in the JARVIS process and do not receive its process environment.
- Egress is denied except for the Python/npm package hosts needed for installation. E2B docs caution that DNS/shared-endpoint allowance can weaken domain-only filtering; this is not described as perfect network isolation. No backend secrets are present in the sandbox even if project code is hostile.

### Job lifecycle and user interface

- Added `backend/app/project_execution_api.py` and mounted routes under `/api/v1/projects/{project_id}/executions`: create (202, explicit approval boolean), get state/logs, cancel, and download artifact.
- A remote build is asynchronous relative to the API request. The frontend polls status and displays actual exit code, bounded logs, failure details, cost estimate, optional preview, expiration, cancel, and artifact download.
- E2B stdout/stderr callbacks retain bounded output (up to 64 KB per command); aggregate API logs are capped at 64 KB with older text omitted. Nonzero SDK command exits retain their actual exit code and output.
- Each sandbox uses the E2B default base template profile (public pricing documents 2 vCPU / 512 MiB), a 600-second provider timeout and only one active execution at a time. Build/test runs are explicitly killed in `finally`; provider timeout is the fallback cleanup boundary.
- Node build output is downloaded only from fixed `source/dist` output, capped at 10 MB. Artifacts are available as gzip download while the service process remains alive.
- Preview uses a static server on a fixed port and fixed project directory. Public traffic is explicitly false by default. Preview cannot be created unless `JARVIS_SANDBOX_PREVIEW_ENABLED=true`; enabling it explicitly requests public E2B traffic and warns in the UI that anyone with the URL can reach the project until the 10-minute expiry. Localhost-only services are disabled for exposure. Preview sandboxes are explicitly destroyed at expiration.

### Fail-closed configuration and estimates

- Defaults: `JARVIS_SANDBOX_ENABLED=false`; no configured provider; no E2B key; `JARVIS_SANDBOX_MAX_RUN_USD=0`; `JARVIS_SANDBOX_PREVIEW_ENABLED=false`.
- E2B is only selected when enabled and `E2B_API_KEY` is present in the backend process. A positive local per-run threshold at least as high as the current estimated maximum (USD 0.01815 for 600 seconds using researched default compute rates) is additionally required. Threshold validation and provider configuration are local server-side; the key is never returned by an API.
- This is a **local estimate/opt-in gate, not a hard spend cap**. E2B billing/plan cost, current rate changes, network/additional charges, taxes and provider invoice behavior are not guarded by a provider-account limit. It must not be treated as guaranteed maximum charge.
- Detailed opt-in procedure and risk notes are in `SANDBOX_EXECUTION_SETUP.md`.

## Research and provider selection

Rechecked the official E2B Python SDK and documentation and reviewed Daytona's official sandbox documentation on 2026-12-20. E2B documents sandbox create/connect/kill and hard timeouts, per-file filesystem upload/download, synchronous command execution results, sandbox public URLs, outbound network allow/deny configuration, preview traffic privacy controls, and per-second compute pricing. The Python package metadata lists `e2b` 2.68.0 with `Requires-Python >=3.11`; its required dependencies were resolved into the project lock.

E2B was selected as the initial adapter because the official Python SDK provides the specific create/file/command/preview/kill lifecycle needed for this local vertical slice. The abstraction keeps a provider replacement possible. Daytona documentation also exposes container and VM sandboxes and was not dismissed as unsuitable; no comparative service/security audit, contract review, DPA/subprocessor review, retention review, account entitlement review or regional validation was performed. E2B terms, account and billing remain unverified.

Sources consulted:

- E2B Python SDK README and PyPI package metadata: https://github.com/e2b-dev/E2B/blob/main/packages/python-sdk/README.md · https://pypi.org/project/e2b/
- Sandbox lifecycle: https://docs.e2b.dev/sandbox
- Filesystem overview/upload: https://docs.e2b.dev/filesystem · https://docs.e2b.dev/filesystem/upload
- Running commands: https://docs.e2b.dev/commands
- Network outbound controls: https://docs.e2b.dev/network/internet-access
- Public sandbox URL behavior: https://docs.e2b.dev/network/public-url
- Public traffic/access controls: https://docs.e2b.dev/network/restrict-public-access
- Pricing: https://e2b.dev/pricing
- Daytona sandbox overview reviewed as a comparison: https://www.daytona.io/docs/en/sandboxes/

Provider documentation is point-in-time reference, not verification of a live account, legal terms, billing quote, support level, or actual security posture.

## Validation

- Backend: `pytest` **108 passed**; `.venv/bin/ruff check app tests` passed; `.venv/bin/ruff format --check app tests` passed.
- Frontend: Vitest **19 passed** in 7 files; `npm run typecheck` passed; `npm run build` passed.
- Isolated SQLite migration upgrade and `alembic check`: passed; “No new upgrade operations detected.”
- `git diff --check` passed after final edits (rerun at phase wrap-up).
- Eight new backend tests exercise safe upload allowlists, path/control metadata exclusion, per-runtime manifest guards, fail-closed default configuration and budget threshold, explicit API approval, background fake Python tests and Node build/artifact download, logs/exit status, synchronization and cleanup.
- Frontend proposal workflow test verifies the execution disclosure, explicit confirmation gate, request payload and visible completion status.
- No provider credentials, E2B account, network sandbox, billable session, live generated-code build, test, or public preview were used.

## Acceptance assessment

| Master-spec acceptance | Result |
|---|---|
| Supported project can build in cloud | Fixed Python/Node build adapters and protocol tested with fake provider; **actual cloud build not run** due no authorized provider activation/key. Not claimed live-accepted. |
| Build logs visible | UI/API poll bounded logs and exit statuses; fake-provider/UI tests pass. Live provider output unverified. |
| Tests collected | Fixed pytest/npm test commands require test declarations and retain their actual outcome; fake acceptance validates log/status path. Live collection output unverified. |
| Supported web application preview | Fixed static preview path; separately gated public traffic and expiry; no live URL created or checked. |
| No ordinary access to JARVIS secrets | No environment inheritance/projection, allowlisted project archive only, provider key confined to backend SDK. Tested locally by synchronization boundary; live sandbox not inspected. |
| Cleanup after use/expiry | Explicit destroy in `finally`; preview expiry destruction and E2B timeout fallback; fake-provider test checks kill on build/test. Live deletion not verified. |
| Clear failure report | Setup/provider/operation failures map to visible failed status; nonzero exit is preserved. Fake-provider/API tests cover lifecycle. |
| JARVIS responsive during remote build | API returns 202 and worker runs via background task/threadpool; frontend status is polled. Local protocol/UI tests pass; no slow live provider was used. |

## Known limitations / manual follow-up

- Remote status/log/artifact records live in backend process memory; only the five most recent jobs are retained, with a 10-minute expiry. JARVIS restart loses the local status view and artifact bytes. E2B's bounded sandbox timeout is the cleanup backstop. Durable resumable execution and disk-backed artifact retention are not implemented.
- No overall daily/monthly sandbox budget ledger or provider-side account spend cap. The positive configured per-run estimate is not a billing guarantee and may become stale.
- E2B SDK/network calls, command behavior, build runtimes, package cache/lock compatibility, artifact transfer and preview link reachability were not live-tested. Package install hooks are disabled for Node, which may make some packages that rely on install scripts fail; such failures are surfaced rather than bypassing the control.
- Egress filtering and DNS/shared endpoints may allow more network behavior than a simple domain allowlist suggests. Projects may be uploaded to the cloud provider. Review current provider privacy/legal terms and project content before enabling.
- Public preview links are bearer-like and expose app content to holders until expiration. Preview stays disabled unless the operator enables it; no link/token is generated in default configuration.
- Run operation always uploads the eligible bounded project snapshot derived from the whole selected project export; there is no per-file upload selection UI. Users must review project contents before starting.
- No manual browser, keyboard/focus, screen-reader, accessibility, target-device, provider outage, API restart/cancel race, or cloud account/billing verification occurred.

## Final boundary

Phase 10 implementation and local automated validation are complete within the scope stated above. **Stop and wait for explicit approval before Phase 11.** Live provider/account activation and any billable sandbox operation also remain unapproved.
