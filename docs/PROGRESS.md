# Development progress

**Last updated:** 2026-12-20 (UTC)
**Branch:** `arena/fe383269-jar`
**Current phase:** Phase 08 — Project Workspaces and File Management, locally implemented and acceptance-tested. Manual browser/device/accessibility QA remains outstanding. Wait for explicit approval before Phase 09.

## Prior phase verification

Phase 07 — Cost Management and Multi-Model Routing — is locally complete within its documented boundaries. It includes provider/model routing, cost reservations and usage reporting with fake-provider tests. Live provider/billing and manual UI verification remain unverified. See `PHASE_07_COMPLETION_REPORT.md`.

## Phase 08 — Project Workspaces and File Management

### Delivered

- Project metadata/catalog with unique UUID directory per project under `<data_dir>/projects/`, expected project folder layout, private file permissions where supported, and managed catalog listing for UI and `project_list` tool.
- Project create/detail/tree APIs; UI project selector and explorer; scoped UTF-8 text creation/edit/read, filename/content search, and saved-versus-current unified diff comparison.
- On-demand project editor module, multi-file tabs, unsaved-change indicators and confirmation on discarding drafts. No third-party editor dependency added.
- Snapshot create/list/restore with SHA-256 content verification and automatic pre-restore rollback snapshot.
- Selected-project ZIP export/import. Exports include eligible source, tests, documentation and summary only; omit operational project metadata, snapshots, artifacts, hidden/credential-like files and oversized files. Imports reject traversal, absolute or invalid paths, unsupported file types, symlinks, duplicate entries, invalid UTF-8/credential-like text, excessive entry counts, and file/archive size violations.
- Configurable max file size (`JARVIS_PROJECT_MAX_FILE_BYTES`, default 262144) and compressed/expanded archive bound (`JARVIS_PROJECT_MAX_ARCHIVE_BYTES`, default 25000000). Explorer marks large files; read/edit operations return controlled errors instead of application failure.
- No migration or production dependency was needed; project records use isolated local `project.json` metadata files and content lives within that project's own directory.

### Validation

- From `backend/`: `.venv/bin/ruff check app migrations tests` passed; `.venv/bin/ruff format --check app migrations tests` passed; `.venv/bin/pytest -q` **82 passed**. Added 15 project-focused tests, including endpoint flow, project isolation, paths and symlinks, large-file behavior, search, snapshot restore, compare, export filtering and ZIP validation.
- From `frontend/`: `npm test -- --reporter=dot` **18 passed** in 6 files; `npm run typecheck` passed; `npm run build` passed. Vite emitted the project workspace/editor as a separate lazy chunk.
- `git diff --check` passed after final edits. No live provider or paid request was made.

### Known limitations / follow-up

- Complete manual target-browser/device, responsive, keyboard/focus and assistive-technology QA. Automated DOM tests do not replace it.
- The editor is a built-in monospaced text area, not a full language-aware IDE; no syntax services, language tooling or external-edit conflict handling.
- Project files, metadata and snapshots are local plaintext, not encrypted at rest. Secret detection is heuristic. Do not import sensitive archives.
- Oversized files are visible but skipped by editor, search, snapshot content capture and ZIP export. Restore preserves oversized files that were not snapshotted.
- No delete/rename lifecycle, code execution, sandbox, external synchronization or unrestricted file access was added.

## Prior phases

Phases 00–06 are complete within their documented scope. Phase 07 remains locally complete with its external-provider limitations. Individual reports are linked from `CURRENT_PHASE.md` and the roadmap.

## Phase boundary

Phase 08 local acceptance work is complete. Do not begin Phase 09 until the user explicitly approves.
