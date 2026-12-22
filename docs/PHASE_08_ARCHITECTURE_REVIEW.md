# Phase 08 Architecture Review — Project Workspaces and File Management

**Date:** 2026-12-20 (UTC)
**Status:** Implemented; review reflects checked-out code and tests.
**Boundary:** Phase 08 only. Phase 09 remains gated on explicit approval.

## 1. Specification interpretation

The master plan calls for project metadata and isolated workspaces; managed file create/edit, tree/search/explorer, on-demand editor, multiple tabs/unsaved state, compare, snapshots/rollback, safe ZIP import/export, configurable size limits, and selected-project exports that keep internal metadata separate. Acceptance also requires project isolation, persistent edits, opening existing projects, rollback, rejection of unsafe archive entries, and controlled large-file behavior.

## 2. Decisions and trade-offs

### Local directory + JSON metadata

A UUID project directory is created under `<data_dir>/projects/<uuid>`, with `source/`, `tests/`, `documentation/`, `snapshots/`, `artifacts/`, `project.json`, and `project_summary.md`. This retains the established local-only storage boundary and avoids unnecessary database tables/migrations for project-scoped files. Metadata stores only project identity/name/description/timestamps. The existing project-list tool now receives the catalog from the trusted service.

### Project-relative allowlisted file operations

Operations accept only conservative relative POSIX paths under `source`, `tests`, and `documentation` (plus the project summary). Hidden names, sensitive suffixes, unsupported/binary extensions, symlinks, traversal and oversized content are rejected. Writes are UTF-8, size-capped, written to a private temporary file then atomically replaced. This is deliberately narrower than arbitrary workspace access; no shell or execution tool is introduced.

### Safe archives and export policy

Imports are raw ZIP bodies streamed under a configured cap. The handler validates archive integrity, entry count, expanded/per-entry size, absolute/traversal/Windows-style paths, symlink entries, duplicate/colliding case-insensitive file paths, allowed root folders/extensions, UTF-8 and common credential-like values before creating the new project. Exports are constructed from eligible selected-project content files, not copied from the entire project root. `project.json`, snapshots, artifacts, hidden files and oversized files never enter ordinary exports. The user receives source content and project summary only, not operational control state.

### Snapshots and editor

Snapshots store eligible text contents with SHA-256 manifests under the project. Restore verifies the full snapshot before mutating the project, saves a fresh pre-restore snapshot, restores content, and removes eligible small files absent from the chosen state. Oversized unmanaged files are left alone. The React editor is lazy-loaded with the Project navigation, supports independent tabs/drafts/unsaved badges and save/compare. A built-in monospace textarea avoids a bundle/dependency increase, trading away IDE features.

## 3. Security and privacy posture

- Project IDs are UUIDs and never expose raw disk paths. Each endpoint resolves inside the managed project root; symlinked project roots/directories/files are rejected.
- Project directories/files are owner-private where POSIX permissions are supported; data is not encrypted at rest.
- Project operations are same-device APIs without authentication, consistent with the rest of the local API. Do not expose the backend to a LAN or public network.
- Common credential-like patterns and private-key headers are blocked on write/import and filtered from export. Screening is incomplete and must not be described as a secret manager.
- ZIP import does not call `extractall`; files are validated and written by the project service. Archive bodies, expansion, file count, and each file are bounded.
- Oversized files are flagged in the tree and return safe 413 responses instead of crashing. Their contents are omitted from search, snapshots, and export.

## 4. Verification evidence

Backend tests verify isolated IDs/layout, read/write persistence, project-bound search, traversal/symlink/sensitive-path rejection, large-file warnings/errors, comparison, restore and rollback snapshot, curated export, invalid/traversal/symlink/oversized ZIP rejection, new project identity, and API flow. Frontend tests verify loading, editing, unsaved state and save. Full backend/frontend lint/test/type/build checks pass as recorded in `PHASE_08_COMPLETION_REPORT.md`.

## 5. Accepted limitations

- Manual browser/visual/accessibility/target-device review remains to be done.
- No syntax highlighting, language server, conflict detection, collaboration, delete/rename, encryption, archive password support, execution, sandbox, sync, or backup automation is part of this phase.
- Snapshot/export exclusions are intentional and mean oversized files do not roll back or export. There is no configurable disk quota or snapshot retention policy yet.
- Local filesystem race behavior beyond the automated symlink checks and platform-specific Windows behavior has not been separately audited.

## Phase gate

The local Phase 08 implementation is complete. Do not begin Phase 09 until the user explicitly approves.
