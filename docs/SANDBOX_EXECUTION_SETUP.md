# Optional E2B sandbox execution setup

Cloud execution is disabled by default. Phase 10 implementation and fake-provider tests do not require an E2B account. Do not create/activate an account, add billing, or run a live sandbox unless separately authorized.

If you later choose to enable it, place configuration only in the backend process environment or ignored backend `.env` file. Never put the provider key in a frontend environment file, project, prompt, API request, test fixture, or source control:

```dotenv
E2B_API_KEY=<provider-issued key>
JARVIS_SANDBOX_PROVIDER=e2b
JARVIS_SANDBOX_ENABLED=true
JARVIS_SANDBOX_MAX_RUN_USD=0.02
# Only if you accept publicly reachable, temporary preview URLs:
JARVIS_SANDBOX_PREVIEW_ENABLED=true
```

The positive per-run threshold must be at least the current computed 10-minute estimate (currently about USD 0.01815 using the researched default E2B sandbox compute rates). The threshold is a local opt-in guard, **not** an account spend cap or guaranteed maximum charge. Recheck current E2B prices, account plan, regional availability and provider terms before use.

Build/test sandbox network traffic is restricted to the Python and npm package registries, but provider DNS/shared-endpoint behavior means this is not a promise of perfect egress isolation. Dependency installation and project build/test code execute in the cloud sandbox. Only filtered, bounded `source/`, `tests/`, and `documentation/` project files are transferred. No JARVIS API/model environment variables are sent.

Previews are off by default. Enabling `JARVIS_SANDBOX_PREVIEW_ENABLED` opts into **public per-sandbox traffic**: anyone who learns the preview URL may reach the project preview until its 10-minute expiry. Do not put credentials, private personal data, or local-service URLs in the project. The UI repeats this warning before showing the preview link.

To start a job, choose Python or Node.js plus build, test, or preview in Project Studio, then explicitly confirm the upload and remote operation. Node projects must include a valid `source/package.json` and `source/package-lock.json`. Python build/test projects must include `source/requirements.txt`; tests also require `tests/` files. Node tests require a `scripts.test`; builds require `scripts.build`. Project content under the selected allowed roots must pass the existing export screening and a 10 MB execution-upload cap.

Jobs and logs are currently in-memory for the running JARVIS process; at most five recent jobs are retained, artifacts/previews expire after 10 minutes, and restarting JARVIS loses the local status view and artifact bytes. The E2B sandbox timeout remains the cleanup backstop. This feature is for a same-device loopback local API only; the project API is not authenticated for LAN/public deployment.
