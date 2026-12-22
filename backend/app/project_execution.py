"""Bounded, provider-neutral remote execution for managed project workspaces.

The execution service never accepts shell commands from the caller. Runtime/operation
pairs map to a fixed command plan and the E2B adapter is not constructed unless the
operator explicitly enables it and supplies a provider key.
"""

from __future__ import annotations

import asyncio
import io
import json
import zipfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Protocol
from uuid import uuid4

from app.config import Settings
from app.projects import ProjectError, ProjectService

Runtime = Literal["python", "node"]
Operation = Literal["build", "test", "preview"]
MAX_FILES = 250
MAX_UPLOAD_BYTES = 10_000_000
MAX_LOG_BYTES = 64_000
MAX_ARTIFACT_BYTES = 10_000_000
MAX_RUN_SECONDS = 600
MAX_COST_ESTIMATE_USD = round((2 * 0.000014 + 0.5 * 0.0000045) * MAX_RUN_SECONDS, 6)
MAX_CONCURRENT_EXECUTIONS = 1
MAX_STORED_EXECUTIONS = 5
SANDBOX_ROOT = "/home/user/project"


class ExecutionError(Exception):
    """Expected, safe-to-report execution failure."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class CommandResult:
    exit_code: int
    stdout: str = ""
    stderr: str = ""


class Sandbox(Protocol):
    """Narrow operations needed from a cloud sandbox implementation."""

    id: str

    def upload_files(self, files: list[tuple[str, bytes]]) -> None: ...

    def execute(self, command: str, *, timeout: int) -> CommandResult: ...

    def start_preview(self, command: str, *, port: int) -> None: ...

    def preview_url(self, port: int) -> str: ...

    def download(self, path: str, *, max_bytes: int) -> bytes | None: ...

    def destroy(self) -> None: ...


class SandboxProvider(Protocol):
    """Provider-neutral sandbox lifecycle abstraction."""

    def create_environment(self, *, timeout_seconds: int) -> Sandbox: ...


@dataclass
class ExecutionRecord:
    id: str
    project_id: str
    runtime: Runtime
    operation: Operation
    status: str
    created_at: str
    expires_at: str
    cost_estimate_usd: float
    logs: str = ""
    exit_code: int | None = None
    error: str | None = None
    preview_url: str | None = None
    artifact: bytes | None = field(default=None, repr=False)
    sandbox_id: str | None = None

    def public(self, *, include_logs: bool = True) -> dict[str, Any]:
        return {
            "id": self.id,
            "project_id": self.project_id,
            "runtime": self.runtime,
            "operation": self.operation,
            "status": self.status,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "cost_estimate_usd": self.cost_estimate_usd,
            "logs": self.logs if include_logs else "",
            "exit_code": self.exit_code,
            "error": self.error,
            "preview_url": self.preview_url,
            "artifact_available": self.artifact is not None,
        }


# Remote code is user-approved but untrusted. Keep package hooks disabled, run only
# fixed operation plans, and never pass through a model/caller-supplied command string.
_COMMANDS: dict[tuple[Runtime, Operation], tuple[str, ...]] = {
    ("python", "build"): (
        (
            "python3 -m pip install --disable-pip-version-check --no-input --no-compile "
            "--no-warn-script-location -r source/requirements.txt"
        ),
        "python3 -m compileall -q source tests",
    ),
    ("python", "test"): (
        (
            "python3 -m pip install --disable-pip-version-check --no-input --no-compile "
            "--no-warn-script-location -r source/requirements.txt"
        ),
        "PYTHONPATH=source python3 -m pytest -q tests",
    ),
    ("node", "build"): (
        "cd source && npm ci --ignore-scripts --no-audit --no-fund",
        "cd source && npm run build",
    ),
    ("node", "test"): (
        "cd source && npm ci --ignore-scripts --no-audit --no-fund",
        "cd source && npm test",
    ),
    ("python", "preview"): ("python3 -m compileall -q source",),
    ("node", "preview"): (
        "cd source && npm ci --ignore-scripts --no-audit --no-fund",
        "cd source && npm run build",
    ),
}


def _node_scripts(files: Mapping[str, bytes]) -> dict[str, str]:
    try:
        package = json.loads(files["source/package.json"])
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ExecutionError(
            "invalid_runtime_manifest", "source/package.json must be valid UTF-8 JSON."
        ) from None
    if not isinstance(package, dict) or not isinstance(package.get("scripts", {}), dict):
        raise ExecutionError(
            "invalid_runtime_manifest", "source/package.json has an invalid scripts section."
        )
    return {
        key: value for key, value in package.get("scripts", {}).items() if isinstance(value, str)
    }


def operation_plan(
    runtime: Runtime, operation: Operation, files: Mapping[str, bytes]
) -> tuple[str, ...]:
    """Return only the approved known plan after checking its required project files."""
    if runtime == "python" and operation in {"build", "test"}:
        if "source/requirements.txt" not in files:
            raise ExecutionError(
                "runtime_manifest_missing", "Python execution requires source/requirements.txt."
            )
        if operation == "test" and not any(path.startswith("tests/") for path in files):
            raise ExecutionError("tests_missing", "This project has no tests/ files to run.")
    if runtime == "node":
        if "source/package.json" not in files:
            raise ExecutionError(
                "runtime_manifest_missing", "Node.js execution requires source/package.json."
            )
        if "source/package-lock.json" not in files:
            raise ExecutionError(
                "lockfile_missing",
                "Node.js execution requires a package lockfile for reproducible installation.",
            )
        scripts = _node_scripts(files)
        if operation == "build" and not scripts.get("build"):
            raise ExecutionError(
                "build_script_missing", "package.json does not define a build script."
            )
        if operation == "test" and not scripts.get("test"):
            raise ExecutionError("tests_missing", "package.json does not define a test script.")
        if operation == "preview" and not scripts.get("build") and "source/index.html" not in files:
            raise ExecutionError(
                "preview_entrypoint_missing",
                "Node.js preview requires a build script or source/index.html.",
            )
    if operation == "preview" and runtime == "python" and "source/index.html" not in files:
        raise ExecutionError(
            "preview_entrypoint_missing", "Python preview requires source/index.html."
        )
    return _COMMANDS[(runtime, operation)]


class E2BSandboxProvider:
    """E2B SDK adapter. API keys remain in the trusted backend environment only."""

    def __init__(self, api_key: str, *, preview_enabled: bool = False) -> None:
        self.api_key = api_key
        self.preview_enabled = preview_enabled

    def create_environment(self, *, timeout_seconds: int) -> Sandbox:
        try:
            from e2b import Sandbox as E2BSandbox
        except ImportError:
            raise ExecutionError(
                "sandbox_dependency_missing",
                "Install the configured E2B SDK to enable cloud execution.",
                503,
            ) from None
        try:
            instance = E2BSandbox.create(
                api_key=self.api_key,
                timeout=timeout_seconds,
                network={
                    "deny_out": ["0.0.0.0/0"],
                    "allow_out": ["pypi.org", "files.pythonhosted.org", "registry.npmjs.org"],
                    "allow_public_traffic": self.preview_enabled,
                    "expose_localhost_ports": False,
                },
            )
        except Exception as exc:  # provider failures are deliberately sanitized
            raise ExecutionError(
                "sandbox_create_failed",
                f"Cloud sandbox creation failed ({type(exc).__name__}).",
                502,
            ) from None
        return _E2BSandbox(instance, self.preview_enabled)


class _E2BSandbox:
    def __init__(self, instance: Any, preview_enabled: bool) -> None:
        self._instance = instance
        self.id = str(getattr(instance, "sandbox_id", "unknown"))
        self.preview_enabled = preview_enabled

    def upload_files(self, files: list[tuple[str, bytes]]) -> None:
        try:
            self._instance.files.write_files(
                [{"path": f"{SANDBOX_ROOT}/{path}", "data": content} for path, content in files]
            )
        except Exception as exc:
            raise ExecutionError(
                "file_sync_failed",
                f"Project file synchronization failed ({type(exc).__name__}).",
                502,
            ) from None

    def execute(self, command: str, *, timeout: int) -> CommandResult:
        from e2b.sandbox.commands.command_handle import CommandExitException

        stdout_parts: list[str] = []
        stderr_parts: list[str] = []
        stdout_remaining = [MAX_LOG_BYTES // 2]
        stderr_remaining = [MAX_LOG_BYTES // 2]

        def capture(target: list[str], remaining: list[int], chunk: str) -> None:
            encoded = chunk.encode("utf-8", errors="replace")[: remaining[0]]
            if encoded:
                target.append(encoded.decode("utf-8", errors="replace"))
                remaining[0] -= len(encoded)

        try:
            result = self._instance.commands.run(
                command,
                cwd=SANDBOX_ROOT,
                timeout=timeout,
                retain_output=False,
                on_stdout=lambda chunk: capture(stdout_parts, stdout_remaining, chunk),
                on_stderr=lambda chunk: capture(stderr_parts, stderr_remaining, chunk),
            )
        except CommandExitException as exc:
            return CommandResult(
                exit_code=int(exc.exit_code),
                stdout="".join(stdout_parts),
                stderr="".join(stderr_parts),
            )
        except Exception as exc:
            raise ExecutionError(
                "remote_command_failed", f"Remote operation failed ({type(exc).__name__}).", 502
            ) from None
        return CommandResult(
            exit_code=int(result.exit_code),
            stdout="".join(stdout_parts),
            stderr="".join(stderr_parts),
        )

    def start_preview(self, command: str, *, port: int) -> None:
        del port
        try:
            self._instance.commands.run(command, cwd=SANDBOX_ROOT, timeout=10, background=True)
        except Exception as exc:
            raise ExecutionError(
                "preview_start_failed",
                f"The preview server could not be started ({type(exc).__name__}).",
                502,
            ) from None

    def preview_url(self, port: int) -> str:
        if not self.preview_enabled:
            raise ExecutionError(
                "preview_disabled", "Public sandbox previews are disabled by the operator.", 403
            )
        return f"https://{self._instance.get_host(port)}"

    def download(self, path: str, *, max_bytes: int) -> bytes | None:
        try:
            contents = self._instance.files.read(path, format="bytes")
        except Exception:
            return None
        data = bytes(contents)
        if len(data) > max_bytes:
            raise ExecutionError(
                "artifact_too_large", "Build artifacts exceed the download limit.", 413
            )
        return data

    def destroy(self) -> None:
        self._instance.kill()


class ExecutionService:
    """Coordinates bounded project-only cloud jobs without blocking the API loop."""

    def __init__(
        self,
        settings: Settings,
        provider_factory: Callable[[], SandboxProvider] | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.settings = settings
        self.provider_factory = provider_factory or self._configured_provider
        self.clock = clock or (lambda: datetime.now(UTC))
        self._records: dict[str, ExecutionRecord] = {}
        self._lock = asyncio.Lock()
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._sandboxes: dict[str, Sandbox] = {}
        self._expiration_tasks: dict[str, asyncio.Task[None]] = {}

    def _configured_provider(self) -> SandboxProvider:
        if not self.settings.sandbox_enabled:
            raise ExecutionError(
                "sandbox_disabled",
                "Cloud execution is disabled. Configure and enable a sandbox provider first.",
                503,
            )
        if self.settings.sandbox_provider != "e2b" or self.settings.e2b_api_key is None:
            raise ExecutionError(
                "sandbox_not_configured", "The E2B provider and API key are not configured.", 503
            )
        return E2BSandboxProvider(
            self.settings.e2b_api_key.get_secret_value(),
            preview_enabled=self.settings.sandbox_preview_enabled,
        )

    async def create(
        self, project_id: str, runtime: Runtime, operation: Operation
    ) -> ExecutionRecord:
        if operation == "preview" and not self.settings.sandbox_preview_enabled:
            raise ExecutionError(
                "preview_disabled", "Public sandbox previews are disabled by the operator.", 403
            )
        try:
            provider = self.provider_factory()
        except ExecutionError:
            raise
        expires = self.clock() + timedelta(seconds=MAX_RUN_SECONDS)
        if self.settings.sandbox_max_run_usd < MAX_COST_ESTIMATE_USD:
            raise ExecutionError(
                "sandbox_budget_not_configured",
                "Configure a per-run sandbox budget above the current estimate before executing.",
                403,
            )
        record = ExecutionRecord(
            id=str(uuid4()),
            project_id=project_id,
            runtime=runtime,
            operation=operation,
            status="queued",
            created_at=self.clock().isoformat(),
            expires_at=expires.isoformat(),
            cost_estimate_usd=MAX_COST_ESTIMATE_USD,
        )
        async with self._lock:
            now = self.clock()
            for execution_id, previous in list(self._records.items()):
                if (
                    now >= datetime.fromisoformat(previous.expires_at)
                    and previous.status != "expired"
                ):
                    previous.status = "expired"
                    previous.preview_url = None
                    previous.artifact = None
                    sandbox = self._sandboxes.pop(execution_id, None)
                    if sandbox is not None:
                        asyncio.create_task(asyncio.to_thread(sandbox.destroy))
            active = [
                item
                for item in self._records.values()
                if item.status in {"queued", "running"}
                or (item.preview_url is not None and now < datetime.fromisoformat(item.expires_at))
            ]
            if len(active) >= MAX_CONCURRENT_EXECUTIONS:
                raise ExecutionError(
                    "sandbox_concurrency_limit",
                    "Only one project execution may run at a time.",
                    429,
                )
            while len(self._records) >= MAX_STORED_EXECUTIONS:
                terminal = [
                    item
                    for item in self._records.values()
                    if item.status not in {"queued", "running"} and item.preview_url is None
                ]
                if not terminal:
                    raise ExecutionError(
                        "sandbox_record_limit",
                        "Too many cloud execution records are still active.",
                        429,
                    )
                oldest = min(terminal, key=lambda item: item.created_at)
                self._records.pop(oldest.id, None)
                self._tasks.pop(oldest.id, None)
            self._records[record.id] = record
            self._tasks[record.id] = asyncio.create_task(self._run(record.id, provider))
        return record

    async def get(self, execution_id: str) -> ExecutionRecord:
        async with self._lock:
            record = self._records.get(execution_id)
            if record is None:
                raise ExecutionError("execution_not_found", "The execution was not found.", 404)
            if (
                self.clock() >= datetime.fromisoformat(record.expires_at)
                and record.status != "expired"
            ):
                record.status = "expired"
                record.preview_url = None
                record.artifact = None
                sandbox = self._sandboxes.pop(execution_id, None)
                if sandbox is not None:
                    asyncio.create_task(asyncio.to_thread(sandbox.destroy))
            return record

    async def cancel(self, execution_id: str) -> ExecutionRecord:
        async with self._lock:
            record = self._records.get(execution_id)
            if record is None:
                raise ExecutionError("execution_not_found", "The execution was not found.", 404)
            task = self._tasks.get(execution_id)
            if task is None or task.done() or record.status not in {"queued", "running"}:
                raise ExecutionError(
                    "execution_not_active", "This execution is no longer active.", 409
                )
            task.cancel()
            record.status = "canceled"
            record.error = "Execution was canceled."
            return record

    async def _run(self, execution_id: str, provider: SandboxProvider) -> None:
        async with self._lock:
            record = self._records[execution_id]
            record.status = "running"
        try:
            project = await asyncio.to_thread(
                ProjectService(self.settings).export_zip, record.project_id
            )
            files = _safe_project_files(project)
            plan = operation_plan(record.runtime, record.operation, files)
            sandbox = await asyncio.to_thread(
                provider.create_environment, timeout_seconds=MAX_RUN_SECONDS
            )
            record.sandbox_id = sandbox.id
            await asyncio.to_thread(sandbox.upload_files, list(files.items()))
            log_chunks: list[str] = []
            for command in plan:
                result = await asyncio.to_thread(sandbox.execute, command, timeout=MAX_RUN_SECONDS)
                log_chunks.append(f"$ {command}\n{result.stdout}\n{result.stderr}".strip())
                record.exit_code = result.exit_code
                record.logs = _bounded_logs(log_chunks)
                if result.exit_code != 0:
                    record.status = "failed"
                    record.error = f"Remote command exited with status {result.exit_code}."
                    return
            if record.operation == "preview":
                preview_root = (
                    "source/dist"
                    if record.runtime == "node" and _node_scripts(files).get("build")
                    else "source"
                )
                await asyncio.to_thread(
                    sandbox.start_preview,
                    f"python3 -m http.server 4173 --bind 0.0.0.0 --directory {preview_root}",
                    port=4173,
                )
                record.preview_url = await asyncio.to_thread(sandbox.preview_url, 4173)
                self._sandboxes[execution_id] = sandbox
                self._expiration_tasks[execution_id] = asyncio.create_task(
                    self._expire_sandbox(execution_id)
                )
            elif record.runtime == "node":
                if _node_scripts(files).get("build"):
                    packed = await asyncio.to_thread(
                        sandbox.execute,
                        "if [ -d source/dist ]; then "
                        "tar -czf /tmp/jarvis-artifact.tar.gz -C source dist; fi",
                        timeout=15,
                    )
                    if packed.exit_code == 0:
                        record.artifact = await asyncio.to_thread(
                            sandbox.download,
                            "/tmp/jarvis-artifact.tar.gz",
                            max_bytes=MAX_ARTIFACT_BYTES,
                        )
            record.status = "completed"
        except asyncio.CancelledError:
            record.status = "canceled"
            record.error = "Execution was canceled."
        except (ExecutionError, ProjectError) as exc:
            record.status = "failed"
            record.error = exc.message if isinstance(exc, ExecutionError) else exc.message
            record.logs = _bounded_logs([record.logs, f"{record.error}"])
        except Exception as exc:  # defensive: details remain in local logs, not exposed
            record.status = "failed"
            record.error = f"Execution failed ({type(exc).__name__})."
            record.logs = _bounded_logs([record.logs, record.error])
        finally:
            if "sandbox" in locals() and not (
                record.operation == "preview" and record.status == "completed"
            ):
                try:
                    await asyncio.to_thread(sandbox.destroy)
                    if record.status == "completed":
                        record.status = "cleaned"
                except Exception:
                    record.error = (
                        "The remote sandbox could not be confirmed destroyed; "
                        "provider expiration remains active."
                    )
                    if record.status == "completed":
                        record.status = "cleanup_failed"

    async def _expire_sandbox(self, execution_id: str) -> None:
        await asyncio.sleep(MAX_RUN_SECONDS)
        sandbox = self._sandboxes.pop(execution_id, None)
        record = self._records.get(execution_id)
        if record is not None:
            record.status = "expired"
            record.preview_url = None
        if sandbox is not None:
            try:
                await asyncio.to_thread(sandbox.destroy)
            except Exception:
                if record is not None:
                    record.error = (
                        "Preview cleanup could not be confirmed; provider timeout is "
                        "the final cleanup boundary."
                    )

    async def artifact(self, execution_id: str) -> bytes:
        record = await self.get(execution_id)
        if record.artifact is None:
            raise ExecutionError(
                "artifact_unavailable", "No build artifact is available for this execution.", 404
            )
        return record.artifact


def _safe_project_files(archive: bytes) -> dict[str, bytes]:
    """Revalidate export ZIP names and bounds before any remote upload."""
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
            infos = zipped.infolist()
            if len(infos) > MAX_FILES:
                raise ExecutionError(
                    "project_too_large", "Project contains too many files for cloud execution.", 413
                )
            files: dict[str, bytes] = {}
            total = 0
            for item in infos:
                name = item.filename
                if (
                    item.is_dir()
                    or name.startswith("/")
                    or "\\" in name
                    or any(part in {"", ".", ".."} for part in name.split("/"))
                ):
                    raise ExecutionError(
                        "unsafe_project_file", "A project path is not safe to synchronize.", 422
                    )
                if name == "project_summary.md":
                    continue
                if not name.startswith(("source/", "tests/", "documentation/")):
                    raise ExecutionError(
                        "unsafe_project_file",
                        "Only project source, tests, and documentation can be synchronized.",
                        422,
                    )
                if item.file_size > 2_000_000:
                    raise ExecutionError(
                        "project_file_too_large",
                        "A project file exceeds the cloud synchronization limit.",
                        413,
                    )
                total += item.file_size
                if total > MAX_UPLOAD_BYTES:
                    raise ExecutionError(
                        "project_too_large",
                        "Project upload exceeds the 10 MB cloud synchronization limit.",
                        413,
                    )
                files[name] = zipped.read(item)
            return files
    except zipfile.BadZipFile:
        raise ExecutionError(
            "project_export_invalid", "The managed project export could not be safely read.", 422
        ) from None


def _bounded_logs(chunks: list[str]) -> str:
    combined = "\n\n".join(chunk for chunk in chunks if chunk)
    encoded = combined.encode("utf-8", errors="replace")
    if len(encoded) <= MAX_LOG_BYTES:
        return combined
    tail = encoded[-MAX_LOG_BYTES:].decode("utf-8", errors="replace")
    return f"[Earlier log output omitted; 64 KB cap.]\n{tail}"
