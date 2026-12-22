# Phase 09 completion report — AI Software Development Engine

**Date:** 2026-12-20 UTC
**Status:** Complete within the automated/local acceptance scope documented below.
**Branch:** `arena/fe383269-jar`
**Scope:** Phase 09 only. Phase 10 has not started and remains gated on explicit user approval.

## Objective

Enable natural-language planning and source generation for a small project in an isolated JARVIS project workspace, with a structured review/approval boundary, targeted modifications, and truthful execution/verification status.

## Delivered

### Backend generation workflow

- Added `backend/app/project_development.py`: two structured provider operations. First analyzes requirements into a short summary, selected template, architecture, environment requirement, testable acceptance checklist, and file manifest. Then emits full file contents in batches of up to four paths.
- Supported template family values: responsive portfolio, task manager, Python CLI, basic FastAPI service, and custom. Template-appropriate manifest rules require a package manifest for the web starters and `requirements.txt` for the Python starters. Every new project requires a README with an actionable startup command or open instruction; a declared environment requirement requires `documentation/environment.example`.
- Enforces bounded inputs and outputs: at most 20 manifest files, up to four generated files/64,000 UTF-8 bytes per group, up to 24 explicitly selected context files, 12,000 bytes per file and 48,000 bytes total. Output size also respects the configured project file cap.
- Validates structured tool-call names/arguments, required fields, template, manifest actions, duplicate paths, and the existing managed project path/type allowlist. Rejects proposals that overwrite an unselected existing path or update a path not present in selected context. Checks generated `package.json` parses as JSON and rejects credential/private-key-like generated content.
- Each provider call uses the existing `ProviderRegistry` (`complex` role, structured-tool capability, allowlist, privacy and pricing checks, cost reservation/settlement). No SDK, paid service, database migration, or production dependency was added.

### Project context and file updates

- Added project-level instructions stored in existing private `project.json` metadata, backward-compatible for existing projects; list responses omit instructions and selected-project detail/tree can provide them. Credential-like instructions are rejected.
- Context paths are project-relative, selected by the user, validated against the project tree and size-limited before file reads. The UI discloses that requirements, saved instructions and selected context go to the configured AI provider.
- Proposals contain file purpose/action, generated UTF-8 content, the prior content for comparison (when updating), and a SHA-256 base digest. Proposal generation is read-only and writes no files.
- Added a separate explicit apply endpoint. It validates the complete submitted file set, path, content/size, and every base digest before writing. New files require an absent base; updates require the exact current digest. Stale content returns `409 project_conflict`. Only proposal paths are changed; unrelated files are not included.
- The project editor displays proposed before/after contents, plan/architecture/checklist, review progress, and an explicit approval confirmation. It blocks apply when existing editor drafts are unsaved and refreshes open tabs after a successful apply.
- `documentation/environment.example` accepts ordinary variable assignments and comments. Sensitive variable names can contain obvious placeholders only (for example `API_KEY=your-api-key-here`); actual credential values and private-key material are rejected. This is a narrowly scoped example-file exception, not a secret store.

### Truthful execution state and scope boundary

- Proposal and apply responses report `execution_status: not_executed` and `verification_status: not_verified`; the UI repeats that state after apply.
- No shell, Python interpreter, package manager, generated test, or generated application is invoked. No sandbox or preview host was added. Phase 10 remains the separately gated execution phase.

### Reliability correction

- Corrected API lifespan cleanup: always dispose the database engine on startup failure; run task-runtime shutdown only after database migrations/catalog initialization completed. Added regression coverage for migration, catalog and recovery failures.

## Validation evidence

- Backend: `.venv/bin/ruff check app tests` passed; `.venv/bin/ruff format --check app tests` passed; `.venv/bin/python -m pytest` — **100 passed**.
- New backend coverage includes structured plan and group parsing, all four demo template families with illustrative starter file sets, README/dependency/environment file rules, malicious paths, unselected-file overwrite prevention, incomplete groups, generated credential rejection, proposal/apply API behavior, no-write-before-approval, stale base conflicts, saved instructions, environment placeholder screening, and startup cleanup.
- Frontend: `npm test -- --reporter=dot` — **19 passed** in 7 test files; `npm run typecheck` passed; `npm run build` passed. Project Studio remains a lazy-loaded feature chunk.
- `git diff --check` passed after final edits. Ruff formatter check: 39 backend files already formatted.
- No live provider request, billing operation, or generated-code execution was performed. No new dependencies or migrations were required.

## Acceptance assessment

| Acceptance area | Result / evidence |
|---|---|
| Natural-language requirements enter a real project workspace | Implemented through project selection/creation followed by the proposal workflow; apply persists the approved implementation into that workspace. |
| Requirements analysis, template selection, architecture and acceptance checklist | Strict structured planning schema and four-template fake-provider acceptance fixtures. |
| Structured validated file manifest and manageable source groups | Manifest/path checks plus 4-file/64 KB generation group caps; malformed/duplicate/unsafe responses rejected. |
| Actual project files, dependency manifest and startup instructions | Generator emits complete file contents; required README/dependency paths and README startup/open instruction are checked. Test fixtures exercise representative implementation bodies; actual live model quality remains unverified. |
| Environment example | `environment_required` is part of the plan; when true, the manifest must include a bounded safe-placeholder example. Sensitive example values are specifically screened. |
| Follow-up targeted updates preserve unrelated files | Only selected files may be marked for update; all unselected existing paths are protected; tests verify unrelated files remain unchanged. |
| Change comparison and human approval | Before/after proposal UI, separate apply endpoint, user confirmation and stale-base SHA-256 checks. |
| Project context and project instructions | User-selected, bounded file context; project-specific instructions persist in project metadata and are included in provider input. |
| Progress visualization | UI workflow checklist marks requirements, architecture/manifest, generation and pending review stages. Provider calls do not stream intermediate stage/token events. |
| Execution/verification claims | Always clearly `not_executed` and `not_verified`; no code execution was added. |

## Limitations and manual follow-up

- Fake providers validate local protocols and representative content only. Live OpenAI/Gemini structured-schema behavior, account eligibility, generated-output usefulness, provider cost and real generated application acceptance were not tested. No paid request was made.
- Do not interpret generated code as safe or working. JARVIS has not run it, and this phase intentionally has no execution environment.
- The proposal is held in client memory and is lost on refresh; generation is not a durable/resumable background task. Multi-call progress is not streamed.
- Apply prevalidates every path/content/base before writing, but writes files sequentially; an operating-system/filesystem failure partway through could leave a partial approved set. A new proposal can be generated and existing project snapshots are available for recovery.
- Manual browser/device/visual/accessibility/keyboard/screen-reader QA remains outstanding, as for Phase 08. No target user machine or Windows filesystem behavior was verified. The API remains same-device/loopback only and unauthenticated.
- Credential screening is heuristic except for the constrained environment-example parser. Project files/instructions remain local plaintext and are not encrypted at rest.

## Final decision

Phase 09 implementation and automated/local acceptance are complete within the limits above. The detailed design and residual risk assessment are in [`PHASE_09_ARCHITECTURE_REVIEW.md`](PHASE_09_ARCHITECTURE_REVIEW.md). **Stop here. Do not begin Phase 10 until the user explicitly approves it.**
