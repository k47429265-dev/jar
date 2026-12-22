"""Isolated local project workspaces, safe file operations, snapshots and archives."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import UUID, uuid4

from app.config import Settings
from app.schemas import contains_credential_like_value

_PROJECT_DIRS = ("source", "tests", "documentation", "snapshots", "artifacts")
_CONTENT_DIRS = ("source", "tests", "documentation")
_ALLOWED_SUFFIXES = frozenset(
    {
        ".txt",
        ".md",
        ".example",
        ".json",
        ".yaml",
        ".yml",
        ".toml",
        ".csv",
        ".py",
        ".js",
        ".jsx",
        ".ts",
        ".tsx",
        ".html",
        ".css",
        ".xml",
        ".sql",
        ".go",
        ".rs",
        ".java",
        ".c",
        ".h",
        ".cpp",
        ".hpp",
    }
)
_DENIED_NAMES = frozenset(
    {
        ".env",
        "credential",
        "credentials",
        "secret",
        "secrets",
        "id_rsa",
        "id_ed25519",
        "known_hosts",
    }
)
_DENIED_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".sqlite", ".db", ".log")
_SAFE_COMPONENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,119}$")
_WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)(api[_-]?key|access[_-]?token|client[_-]?secret|password)\s*[:=]"
)
_ENV_SECRET_NAME = re.compile(r"(?i)(api[_-]?key|token|secret|password|authorization)")
_ENV_PLACEHOLDER = re.compile(
    r"(?i)(?:your[-_][A-Za-z0-9_.-]+|<[^<>]{1,80}>|"
    r"(?:replace|change)[-_ ]?me|example(?:[-_ ]value)?)"
)
_ENV_ASSIGNMENT = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")


class ProjectError(Exception):
    """Stable project-domain error safe to return to local API clients."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _read_bounded(path: Path, maximum: int) -> bytes:
    with path.open("rb") as stream:
        return stream.read(maximum + 1)


def _clean_text(value: str, *, maximum: int) -> str:
    clean = value.strip()
    if not clean or len(clean) > maximum or contains_credential_like_value(clean):
        raise ProjectError("invalid_metadata", "Project metadata is not accepted.")
    return clean


def _valid_relative_path(raw: str) -> PurePosixPath:
    if not raw or len(raw) > 512 or "\\" in raw or "\x00" in raw:
        raise ProjectError("invalid_path", "The project file path is not accepted.")
    raw_parts = raw.split("/")
    path = PurePosixPath(raw)
    if (
        path.is_absolute()
        or any(part in {"", ".", ".."} for part in raw_parts)
        or any(
            not _SAFE_COMPONENT.fullmatch(part)
            or part.split(".", 1)[0].upper() in _WINDOWS_RESERVED_NAMES
            or part.endswith((".", " "))
            for part in raw_parts
        )
    ):
        raise ProjectError("invalid_path", "The project file path is not accepted.")
    if any(
        part.startswith(".") or part.casefold().split(".", 1)[0] in _DENIED_NAMES
        for part in path.parts
    ):
        raise ProjectError(
            "file_not_allowed", "Hidden and sensitive project files are not available."
        )
    if path.parts[0] not in _CONTENT_DIRS and path.parts != ("project_summary.md",):
        raise ProjectError(
            "invalid_path", "Project files must be under source, tests, or documentation."
        )
    if path.name.casefold().endswith(_DENIED_SUFFIXES):
        raise ProjectError(
            "file_not_allowed", "Sensitive or binary project files are not available."
        )
    if path.suffix.lower() not in _ALLOWED_SUFFIXES:
        raise ProjectError(
            "file_not_allowed", "This file type is not supported in the project editor."
        )
    return path


def _safe_environment_example(text: str) -> str:
    """Allow obvious placeholders for secret variables, never actual credential values."""
    if "-----BEGIN" in text:
        raise ProjectError(
            "secret_detected",
            "Files that appear to contain credentials cannot be stored or exported.",
        )
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = _ENV_ASSIGNMENT.fullmatch(stripped)
        if match is None:
            raise ProjectError(
                "invalid_environment_example",
                "Environment examples must contain variable assignments or comments only.",
            )
        name, raw_value = match.groups()
        value = raw_value.strip().strip("\\\"'").strip()
        if _ENV_SECRET_NAME.search(name):
            if value and not _ENV_PLACEHOLDER.fullmatch(value):
                raise ProjectError(
                    "secret_detected",
                    "Environment examples may contain placeholders, not actual credentials.",
                )
        elif contains_credential_like_value(value):
            raise ProjectError(
                "secret_detected",
                "Files that appear to contain credentials cannot be stored or exported.",
            )
    return text


def _safe_text(path: Path, data: bytes) -> str:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise ProjectError(
            "file_not_text", "The project editor supports UTF-8 text files only.", 415
        ) from None
    if path.name == "environment.example":
        return _safe_environment_example(text)
    if (
        contains_credential_like_value(text)
        or _SECRET_ASSIGNMENT.search(text)
        or any(
            token in text
            for token in ("-----BEGIN PRIVATE KEY-----", "-----BEGIN RSA PRIVATE KEY-----")
        )
    ):
        raise ProjectError(
            "secret_detected",
            "Files that appear to contain credentials cannot be stored or exported.",
        )
    return text


class ProjectService:
    """Owns application-managed project directories under the app data root."""

    def __init__(self, settings: Settings) -> None:
        self.root = settings.data_dir / "projects"
        self.max_file_bytes = settings.project_max_file_bytes
        self.max_archive_bytes = settings.project_max_archive_bytes
        if self.root.is_symlink():
            raise ProjectError(
                "project_storage_unavailable", "Project storage could not be safely opened.", 500
            )
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.root.is_symlink() or not self.root.is_dir():
            raise ProjectError(
                "project_storage_unavailable", "Project storage could not be safely opened.", 500
            )
        try:
            self.root.chmod(0o700)
        except OSError:
            pass

    def _directory(self, project_id: str) -> Path:
        try:
            normalized = str(UUID(project_id))
        except (ValueError, TypeError):
            raise ProjectError("project_not_found", "The project was not found.", 404) from None
        directory = self.root / normalized
        if directory.is_symlink() or not directory.is_dir():
            raise ProjectError("project_not_found", "The project was not found.", 404)
        return directory

    @staticmethod
    def _metadata(directory: Path) -> dict[str, Any]:
        try:
            metadata_path = directory / "project.json"
            if metadata_path.is_symlink():
                raise ValueError
            raw_metadata = _read_bounded(metadata_path, 8192)
            if len(raw_metadata) > 8192:
                raise ValueError
            stored = json.loads(raw_metadata.decode("utf-8"))
            if not isinstance(stored, dict):
                raise ValueError
            project_id = str(UUID(stored["id"]))
            name = stored["name"]
            description = stored.get("description", "")
            instructions = stored.get("instructions", "")
            created_at = stored["created_at"]
            updated_at = stored["updated_at"]
            if (
                project_id != directory.name
                or not isinstance(name, str)
                or not name.strip()
                or len(name) > 100
                or contains_credential_like_value(name)
                or not isinstance(description, str)
                or len(description) > 1000
                or contains_credential_like_value(description)
                or not isinstance(instructions, str)
                or len(instructions) > 4000
                or contains_credential_like_value(instructions)
                or not isinstance(created_at, str)
                or not isinstance(updated_at, str)
            ):
                raise ValueError
            return {
                "id": project_id,
                "name": name,
                "description": description,
                "instructions": instructions,
                "created_at": created_at,
                "updated_at": updated_at,
            }
        except (OSError, ValueError, KeyError, TypeError, UnicodeDecodeError, json.JSONDecodeError):
            raise ProjectError(
                "project_unavailable", "Project metadata could not be read.", 500
            ) from None

    def list_projects(self) -> list[dict[str, Any]]:
        projects: list[dict[str, Any]] = []
        for directory in self.root.iterdir():
            if directory.is_symlink() or not directory.is_dir():
                continue
            try:
                metadata = self._metadata(directory)
                metadata.pop("instructions", None)
                projects.append(metadata)
            except ProjectError:
                continue
        return sorted(
            projects,
            key=lambda item: (str(item.get("updated_at", "")), str(item.get("id", ""))),
            reverse=True,
        )

    def create(self, name: str, description: str = "") -> dict[str, Any]:
        name = _clean_text(name, maximum=100)
        if len(description) > 1000 or contains_credential_like_value(description):
            raise ProjectError("invalid_metadata", "Project metadata is not accepted.")
        project_id = str(uuid4())
        directory = self.root / project_id
        directory.mkdir(mode=0o700)
        for subdir in _PROJECT_DIRS:
            (directory / subdir).mkdir(mode=0o700)
        (directory / "project_summary.md").write_text(
            f"# {name}\n\n{description.strip()}\n", encoding="utf-8"
        )
        metadata = {
            "id": project_id,
            "name": name,
            "description": description.strip(),
            "instructions": "",
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }
        self._save_metadata(directory, metadata)
        return metadata

    @staticmethod
    def _save_metadata(directory: Path, metadata: dict[str, Any]) -> None:
        descriptor, temp_name = tempfile.mkstemp(prefix=".project-", dir=directory)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                stream.write(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.chmod(temp_name, 0o600)
            except OSError:
                pass
            os.replace(temp_name, directory / "project.json")
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    def get(self, project_id: str) -> dict[str, Any]:
        directory = self._directory(project_id)
        return self._metadata(directory)

    def set_instructions(self, project_id: str, instructions: str) -> dict[str, Any]:
        """Save project-specific generation guidance without storing secrets."""
        if (
            len(instructions) > 4000
            or contains_credential_like_value(instructions)
            or _SECRET_ASSIGNMENT.search(instructions)
        ):
            raise ProjectError("invalid_instructions", "Project instructions are not accepted.")
        directory = self._directory(project_id)
        metadata = self._metadata(directory)
        metadata["instructions"] = instructions.strip()
        metadata["updated_at"] = _utc_now()
        self._save_metadata(directory, metadata)
        return {"instructions": metadata["instructions"], "updated_at": metadata["updated_at"]}

    def _resolve_file(
        self, directory: Path, raw_path: str, *, must_exist: bool = False
    ) -> tuple[Path, PurePosixPath]:
        relative = _valid_relative_path(raw_path)
        target = directory.joinpath(*relative.parts)
        current = directory
        for part in relative.parts[:-1]:
            current = current / part
            if current.is_symlink():
                raise ProjectError(
                    "invalid_path", "Symbolic links are not supported in project files."
                )
            if current.exists() and not current.is_dir():
                raise ProjectError("invalid_path", "The project path is not a directory.")
        if target.is_symlink():
            raise ProjectError("invalid_path", "Symbolic links are not supported in project files.")
        if must_exist and not target.is_file():
            raise ProjectError("file_not_found", "The project file was not found.", 404)
        return target, relative

    def read_file(self, project_id: str, path: str) -> dict[str, Any]:
        directory = self._directory(project_id)
        target, relative = self._resolve_file(directory, path, must_exist=True)
        if target.stat().st_size > self.max_file_bytes:
            raise ProjectError(
                "file_too_large",
                f"File exceeds the configured {self.max_file_bytes}-byte editor limit.",
                413,
            )
        try:
            data = _read_bounded(target, self.max_file_bytes)
            if len(data) > self.max_file_bytes:
                raise ProjectError(
                    "file_too_large",
                    f"File exceeds the configured {self.max_file_bytes}-byte editor limit.",
                    413,
                )
            content = _safe_text(target, data)
        except UnicodeDecodeError:
            raise ProjectError(
                "file_not_text", "The project editor supports UTF-8 text files only.", 415
            ) from None
        return {
            "path": relative.as_posix(),
            "content": content,
            "size_bytes": target.stat().st_size,
        }

    def write_file(self, project_id: str, path: str, content: str) -> dict[str, Any]:
        directory = self._directory(project_id)
        target, relative = self._resolve_file(directory, path)
        encoded = content.encode("utf-8")
        if len(encoded) > self.max_file_bytes:
            raise ProjectError(
                "file_too_large",
                f"File exceeds the configured {self.max_file_bytes}-byte limit.",
                413,
            )
        _safe_text(target, encoded)
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Recheck after parent creation so a symlink cannot redirect a write.
        self._resolve_file(directory, relative.as_posix())
        fd, temp_name = tempfile.mkstemp(prefix=".jarvis-", dir=target.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temp_name, 0o600)
            os.replace(temp_name, target)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
        metadata = self._metadata(directory)
        metadata["updated_at"] = _utc_now()
        self._save_metadata(directory, metadata)
        return {
            "path": relative.as_posix(),
            "size_bytes": len(encoded),
            "updated_at": metadata["updated_at"],
        }

    def apply_generated_files(
        self, project_id: str, changes: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Apply only explicitly approved files whose base versions still match."""
        directory = self._directory(project_id)
        prepared: list[tuple[str, str, str | None]] = []
        seen: set[str] = set()
        for change in changes:
            path = change.get("path")
            content = change.get("content")
            expected_hash = change.get("base_sha256")
            if (
                not isinstance(path, str)
                or not isinstance(content, str)
                or (expected_hash is not None and not isinstance(expected_hash, str))
            ):
                raise ProjectError("invalid_generation", "The approved file changes are not valid.")
            target, relative = self._resolve_file(directory, path)
            normalized = relative.as_posix()
            if normalized in seen:
                raise ProjectError(
                    "invalid_generation", "The approved changes contain duplicate paths."
                )
            seen.add(normalized)
            encoded = content.encode("utf-8")
            if len(encoded) > self.max_file_bytes:
                raise ProjectError(
                    "file_too_large",
                    f"File exceeds the configured {self.max_file_bytes}-byte limit.",
                    413,
                )
            _safe_text(target, encoded)
            actual_hash = None
            if target.exists():
                if not target.is_file() or target.is_symlink():
                    raise ProjectError("invalid_path", "The project path is not a regular file.")
                actual_hash = hashlib.sha256(_read_bounded(target, self.max_file_bytes)).hexdigest()
            if actual_hash != expected_hash:
                raise ProjectError(
                    "project_conflict",
                    "A proposed file changed after generation. Generate a fresh comparison "
                    "before applying.",
                    409,
                )
            prepared.append((normalized, content, expected_hash))
        if not prepared:
            raise ProjectError("invalid_generation", "No generated files were approved.")
        # Every path, size, content rule, and base hash is checked before the first write.
        return [self.write_file(project_id, path, content) for path, content, _ in prepared]

    def tree(self, project_id: str) -> dict[str, Any]:
        directory = self._directory(project_id)

        def walk(base: Path, relative: Path = Path()) -> list[dict[str, Any]]:
            entries: list[dict[str, Any]] = []
            for child in sorted(base.iterdir(), key=lambda p: (not p.is_dir(), p.name.casefold())):
                if child.is_symlink() or child.name.startswith("."):
                    continue
                child_relative = relative / child.name
                if child.is_dir():
                    if relative == Path() and child.name not in _CONTENT_DIRS:
                        continue
                    if relative != Path() and (
                        not _SAFE_COMPONENT.fullmatch(child.name)
                        or child.name.split(".", 1)[0].upper() in _WINDOWS_RESERVED_NAMES
                    ):
                        continue
                    entries.append(
                        {
                            "name": child.name,
                            "path": child_relative.as_posix(),
                            "type": "directory",
                            "children": walk(child, child_relative),
                        }
                    )
                elif child.is_file():
                    try:
                        _valid_relative_path(child_relative.as_posix())
                    except ProjectError:
                        continue
                    size = child.stat().st_size
                    entries.append(
                        {
                            "name": child.name,
                            "path": child_relative.as_posix(),
                            "type": "file",
                            "size_bytes": size,
                            "too_large": size > self.max_file_bytes,
                        }
                    )
            return entries

        metadata = self._metadata(directory)
        return {
            "project": metadata,
            "entries": walk(directory),
            "max_file_bytes": self.max_file_bytes,
        }

    def search(self, project_id: str, query: str, limit: int = 100) -> list[dict[str, Any]]:
        directory = self._directory(project_id)
        needle = query.strip().casefold()
        if not needle or len(needle) > 120:
            raise ProjectError("invalid_query", "Search text must be between 1 and 120 characters.")
        matches: list[dict[str, Any]] = []
        for base_name in _CONTENT_DIRS:
            base = directory / base_name
            for path in base.rglob("*"):
                if (
                    path.is_symlink()
                    or not path.is_file()
                    or path.stat().st_size > self.max_file_bytes
                ):
                    continue
                relative = path.relative_to(directory).as_posix()
                try:
                    checked = _valid_relative_path(relative)
                    data = _read_bounded(path, self.max_file_bytes)
                    if len(data) > self.max_file_bytes:
                        continue
                    text = _safe_text(path, data)
                except (ProjectError, UnicodeDecodeError):
                    continue
                if needle in checked.name.casefold() or needle in text.casefold():
                    lines = [
                        i
                        for i, line in enumerate(text.splitlines(), 1)
                        if needle in line.casefold()
                    ]
                    matches.append({"path": relative, "lines": lines[:20]})
                    if len(matches) >= limit:
                        return matches
        return matches

    def compare(self, project_id: str, path: str, other_content: str) -> dict[str, Any]:
        current = self.read_file(project_id, path)["content"]
        import difflib

        return {
            "path": path,
            "diff": "".join(
                difflib.unified_diff(
                    current.splitlines(keepends=True),
                    other_content.splitlines(keepends=True),
                    fromfile="saved",
                    tofile="comparison",
                )
            ),
        }

    def create_snapshot(self, project_id: str, label: str = "") -> dict[str, Any]:
        directory = self._directory(project_id)
        if len(label) > 100 or contains_credential_like_value(label):
            raise ProjectError("invalid_metadata", "Snapshot label is not accepted.")
        snapshot_id = str(uuid4())
        snapshot_dir = directory / "snapshots" / snapshot_id
        snapshot_dir.mkdir(mode=0o700)
        files: list[dict[str, Any]] = []
        for name in (*_CONTENT_DIRS, "project_summary.md"):
            base = directory / name
            for source in [base] if base.is_file() else base.rglob("*") if base.exists() else []:
                if source.is_symlink() or not source.is_file():
                    continue
                relative = source.relative_to(directory)
                if source.stat().st_size > self.max_file_bytes:
                    continue
                try:
                    _valid_relative_path(relative.as_posix())
                    content = _read_bounded(source, self.max_file_bytes)
                    if len(content) > self.max_file_bytes:
                        continue
                    _safe_text(source, content)
                except ProjectError:
                    continue
                dest = snapshot_dir / relative
                dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                dest.write_bytes(content)
                files.append(
                    {"path": relative.as_posix(), "sha256": hashlib.sha256(content).hexdigest()}
                )
        manifest = {
            "id": snapshot_id,
            "label": label.strip(),
            "created_at": _utc_now(),
            "files": files,
        }
        (snapshot_dir / "snapshot.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        return manifest

    def list_snapshots(self, project_id: str) -> list[dict[str, Any]]:
        directory = self._directory(project_id)
        results = []
        for snapshot in (directory / "snapshots").iterdir():
            if snapshot.is_symlink() or not snapshot.is_dir():
                continue
            manifest_path = snapshot / "snapshot.json"
            if manifest_path.is_symlink():
                continue
            try:
                manifest_data = _read_bounded(manifest_path, 1_000_000)
                if len(manifest_data) > 1_000_000:
                    continue
                manifest = json.loads(manifest_data.decode("utf-8"))
                if (
                    not isinstance(manifest, dict)
                    or manifest.get("id") != snapshot.name
                    or not isinstance(manifest.get("label"), str)
                    or not isinstance(manifest.get("created_at"), str)
                    or not isinstance(manifest.get("files"), list)
                ):
                    continue
                results.append(manifest)
            except (OSError, ValueError, UnicodeDecodeError, json.JSONDecodeError):
                continue
        return sorted(results, key=lambda item: str(item.get("created_at", "")), reverse=True)

    def restore_snapshot(self, project_id: str, snapshot_id: str) -> dict[str, Any]:
        directory = self._directory(project_id)
        try:
            snapshot_id = str(UUID(snapshot_id))
        except (ValueError, TypeError):
            raise ProjectError("snapshot_not_found", "The snapshot was not found.", 404) from None
        snapshot = directory / "snapshots" / snapshot_id
        if snapshot.is_symlink() or not snapshot.is_dir():
            raise ProjectError("snapshot_not_found", "The snapshot was not found.", 404)
        manifest_path = snapshot / "snapshot.json"
        if manifest_path.is_symlink():
            raise ProjectError("snapshot_corrupt", "The snapshot could not be verified.", 409)
        try:
            manifest_data = _read_bounded(manifest_path, 1_000_000)
            if len(manifest_data) > 1_000_000:
                raise ValueError
            manifest = json.loads(manifest_data.decode("utf-8"))
            if manifest.get("id") != snapshot_id or not isinstance(manifest.get("files"), list):
                raise ValueError
            restored_files: list[tuple[str, bytes]] = []
            restore_set: set[str] = set()
            for item in manifest["files"]:
                relative = _valid_relative_path(item["path"])
                path_name = relative.as_posix()
                if path_name in restore_set:
                    raise ValueError
                restore_set.add(path_name)
                source, _ = self._resolve_file(snapshot, path_name, must_exist=True)
                data = _read_bounded(source, self.max_file_bytes)
                if (
                    len(data) > self.max_file_bytes
                    or hashlib.sha256(data).hexdigest() != item["sha256"]
                ):
                    raise ValueError
                _safe_text(source, data)
                restored_files.append((path_name, data))
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            UnicodeDecodeError,
            json.JSONDecodeError,
            ProjectError,
        ):
            raise ProjectError(
                "snapshot_corrupt", "The snapshot could not be verified.", 409
            ) from None
        # Capture the current tree first, so rollback is itself recoverable.
        before = self.create_snapshot(project_id, "Before restore")
        for base_name in _CONTENT_DIRS:
            base = directory / base_name
            for existing in base.rglob("*"):
                if existing.is_symlink() or not existing.is_file():
                    continue
                relative = existing.relative_to(directory).as_posix()
                try:
                    _valid_relative_path(relative)
                except ProjectError:
                    continue
                if relative not in restore_set and existing.stat().st_size <= self.max_file_bytes:
                    existing.unlink()
        for path_name, data in restored_files:
            self.write_file(project_id, path_name, data.decode("utf-8"))
        return {"restored_snapshot_id": snapshot_id, "rollback_snapshot_id": before["id"]}

    def export_zip(self, project_id: str) -> bytes:
        directory = self._directory(project_id)
        import io

        output = io.BytesIO()
        exported_count = 0
        total_exported_bytes = 0
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name in (*_CONTENT_DIRS, "project_summary.md"):
                base = directory / name
                for path in [base] if base.is_file() else base.rglob("*") if base.exists() else []:
                    if (
                        path.is_symlink()
                        or not path.is_file()
                        or path.stat().st_size > self.max_file_bytes
                    ):
                        continue
                    relative = path.relative_to(directory).as_posix()
                    try:
                        _valid_relative_path(relative)
                        data = _read_bounded(path, self.max_file_bytes)
                        if len(data) > self.max_file_bytes:
                            continue
                        _safe_text(path, data)
                    except ProjectError:
                        continue
                    total_exported_bytes += len(data)
                    if total_exported_bytes > self.max_archive_bytes:
                        raise ProjectError(
                            "archive_too_large",
                            "The expanded project export exceeds the configured archive limit.",
                            413,
                        )
                    archive.writestr(relative, data)
                    exported_count += 1
                    if exported_count > 2000:
                        raise ProjectError(
                            "archive_too_large",
                            "The project contains too many exportable files.",
                            413,
                        )
                    if output.tell() > self.max_archive_bytes:
                        raise ProjectError(
                            "archive_too_large",
                            "The project export exceeds the configured archive limit.",
                            413,
                        )
        if output.tell() > self.max_archive_bytes:
            raise ProjectError(
                "archive_too_large", "The project export exceeds the configured archive limit.", 413
            )
        return output.getvalue()

    def import_zip(self, name: str, description: str, archive_data: bytes) -> dict[str, Any]:
        if len(archive_data) > self.max_archive_bytes:
            raise ProjectError(
                "archive_too_large", "The uploaded archive exceeds the configured limit.", 413
            )
        try:
            archive = zipfile.ZipFile(__import__("io").BytesIO(archive_data))
        except (zipfile.BadZipFile, OSError):
            raise ProjectError(
                "invalid_archive", "The uploaded file is not a valid ZIP archive."
            ) from None
        items: list[tuple[str, bytes]] = []
        seen_paths: set[str] = set()
        total = 0
        with archive:
            infos = archive.infolist()
            if len(infos) > 2000:
                raise ProjectError(
                    "archive_too_large", "The archive contains too many entries.", 413
                )
            for info in infos:
                name_in_zip = info.filename
                mode = info.external_attr >> 16
                if stat.S_ISLNK(mode):
                    raise ProjectError(
                        "unsafe_archive", "Symbolic links are not allowed in project archives."
                    )
                if info.is_dir():
                    directory_name = name_in_zip.rstrip("/")
                    if (
                        not directory_name
                        or "\\" in directory_name
                        or PurePosixPath(directory_name).is_absolute()
                        or any(part in {"", ".", ".."} for part in directory_name.split("/"))
                        or any(
                            not _SAFE_COMPONENT.fullmatch(part)
                            or part.split(".", 1)[0].upper() in _WINDOWS_RESERVED_NAMES
                            for part in directory_name.split("/")
                        )
                        or PurePosixPath(directory_name).parts[0] not in _CONTENT_DIRS
                    ):
                        raise ProjectError(
                            "unsafe_archive", "The archive contains an unsafe directory entry."
                        )
                    continue
                relative = _valid_relative_path(name_in_zip)
                normalized_path = relative.as_posix().casefold()
                if normalized_path in seen_paths:
                    raise ProjectError(
                        "unsafe_archive", "The archive contains duplicate file paths."
                    )
                seen_paths.add(normalized_path)
                if relative.parts[0] not in _CONTENT_DIRS and relative.parts != (
                    "project_summary.md",
                ):
                    raise ProjectError(
                        "unsafe_archive",
                        "The archive contains files outside project content folders.",
                    )
                if info.file_size > self.max_file_bytes:
                    raise ProjectError(
                        "file_too_large",
                        "An archive file exceeds the configured project file limit.",
                        413,
                    )
                total += info.file_size
                if total > self.max_archive_bytes:
                    raise ProjectError(
                        "archive_too_large",
                        "The expanded archive exceeds the configured limit.",
                        413,
                    )
                try:
                    with archive.open(info, "r") as stream:
                        data = stream.read(self.max_file_bytes + 1)
                except (OSError, RuntimeError, NotImplementedError, zipfile.BadZipFile):
                    raise ProjectError(
                        "invalid_archive", "The uploaded ZIP contents could not be read."
                    ) from None
                if len(data) > self.max_file_bytes or len(data) != info.file_size:
                    raise ProjectError(
                        "file_too_large",
                        "An archive file exceeds the configured project file limit.",
                        413,
                    )
                _safe_text(Path(info.filename), data)
                items.append((relative.as_posix(), data))
        project = self.create(name, description)
        try:
            for relative, data in items:
                self.write_file(project["id"], relative, data.decode("utf-8"))
        except Exception:
            shutil.rmtree(self.root / project["id"], ignore_errors=True)
            raise
        return self.get(project["id"])
