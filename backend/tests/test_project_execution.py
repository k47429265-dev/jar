"""Local acceptance coverage for bounded sandbox operations without live provider calls."""

from __future__ import annotations

import io
import time
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from app.config import Settings
from app.main import create_app
from app.project_execution import (
    CommandResult,
    ExecutionError,
    ExecutionRecord,
    ExecutionService,
    _safe_project_files,
    operation_plan,
)
from app.projects import ProjectService
from fastapi.testclient import TestClient


class FakeSandbox:
    id = "test-sandbox"

    def __init__(self) -> None:
        self.uploaded: list[tuple[str, bytes]] = []
        self.commands: list[str] = []
        self.destroyed = False

    def upload_files(self, files: list[tuple[str, bytes]]) -> None:
        self.uploaded.extend(files)

    def execute(self, command: str, *, timeout: int) -> CommandResult:
        assert timeout <= 600
        self.commands.append(command)
        return CommandResult(0, "checks passed", "")

    def start_preview(self, command: str, *, port: int) -> None:
        assert port == 4173
        self.commands.append(command)

    def preview_url(self, port: int) -> str:
        assert port == 4173
        return "https://4173-test.e2b.app"

    def download(self, path: str, *, max_bytes: int) -> bytes | None:
        return b"artifact" if path.endswith("jarvis-artifact.tar.gz") else None

    def destroy(self) -> None:
        self.destroyed = True


class FakeProvider:
    def __init__(self) -> None:
        self.sandboxes: list[FakeSandbox] = []

    def create_environment(self, *, timeout_seconds: int) -> FakeSandbox:
        assert timeout_seconds == 600
        sandbox = FakeSandbox()
        self.sandboxes.append(sandbox)
        return sandbox


def make_zip(items: dict[str, bytes]) -> bytes:
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, content in items.items():
            archive.writestr(name, content)
    return stream.getvalue()


def test_safe_upload_rejects_paths_outside_managed_project_roots() -> None:
    with pytest.raises(ExecutionError, match="Only project source"):
        _safe_project_files(make_zip({".env": b"key=secret"}))
    with pytest.raises(ExecutionError, match="not safe"):
        _safe_project_files(make_zip({"source/../../outside.py": b"print(1)"}))


def test_upload_is_bounded_and_excludes_control_metadata() -> None:
    files = _safe_project_files(
        make_zip(
            {
                "source/main.py": b"print('safe')",
                "project_summary.md": b"private project control metadata",
            }
        )
    )
    assert files == {"source/main.py": b"print('safe')"}


def test_fixed_operations_require_expected_manifests_and_tests() -> None:
    with pytest.raises(ExecutionError, match="requirements.txt"):
        operation_plan("python", "build", {"source/main.py": b"pass"})
    with pytest.raises(ExecutionError, match="no tests"):
        operation_plan("python", "test", {"source/requirements.txt": b"pytest"})
    assert (
        operation_plan(
            "python",
            "test",
            {"source/requirements.txt": b"pytest", "tests/test_ok.py": b"def test_ok(): pass"},
        )[-1]
        == "PYTHONPATH=source python3 -m pytest -q tests"
    )
    assert (
        "--ignore-scripts"
        in operation_plan(
            "node",
            "build",
            {
                "source/package.json": b'{"scripts":{"build":"vite build"}}',
                "source/package-lock.json": b"{}",
            },
        )[0]
    )


def test_cloud_execution_disabled_by_default(tmp_path: Path) -> None:
    service = ExecutionService(Settings(data_dir=tmp_path))
    with pytest.raises(ExecutionError, match="disabled"):
        import asyncio

        asyncio.run(service.create("project", "python", "build"))


def test_expiration_clears_preview_url_and_artifact(tmp_path: Path) -> None:
    import asyncio

    now = datetime.now(UTC)
    service = ExecutionService(Settings(data_dir=tmp_path), clock=lambda: now)
    record = ExecutionRecord(
        id="execution-expired",
        project_id="project",
        runtime="node",
        operation="build",
        status="cleaned",
        created_at=(now - timedelta(minutes=11)).isoformat(),
        expires_at=(now - timedelta(minutes=1)).isoformat(),
        cost_estimate_usd=0.01815,
        preview_url="https://preview.example",
        artifact=b"artifact",
    )
    service._records[record.id] = record
    expired = asyncio.run(service.get(record.id))
    assert expired.status == "expired"
    assert expired.preview_url is None
    assert expired.artifact is None


def test_execution_requires_positive_estimated_cost_ceiling(tmp_path: Path) -> None:
    import asyncio

    settings = Settings(
        data_dir=tmp_path,
        sandbox_enabled=True,
        sandbox_provider="e2b",
        sandbox_max_run_usd=0,
    )
    provider = FakeProvider()
    service = ExecutionService(settings, provider_factory=lambda: provider)
    with pytest.raises(ExecutionError, match="sandbox budget"):
        asyncio.run(service.create("project", "python", "build"))
    assert provider.sandboxes == []


def test_api_runs_fixed_operation_in_background_and_reports_logs(tmp_path: Path) -> None:
    from app.database import Database

    database = Database.for_path(tmp_path / "jarvis.sqlite3")
    settings = Settings(
        environment="test",
        data_dir=database.data_dir,
        sandbox_enabled=True,
        sandbox_provider="e2b",
        sandbox_max_run_usd=0.02,
    )
    app = create_app(settings, database)
    provider = FakeProvider()
    app.state.project_execution_service = ExecutionService(
        settings, provider_factory=lambda: provider
    )
    with TestClient(app) as client:
        project = client.post("/api/v1/projects", json={"name": "Run tests"}).json()
        ProjectService(settings).write_file(project["id"], "source/requirements.txt", "pytest==8.0")
        ProjectService(settings).write_file(project["id"], "source/main.py", "print('hello')")
        ProjectService(settings).write_file(
            project["id"], "tests/test_hello.py", "def test_hello(): assert True"
        )

        path = f"/api/v1/projects/{project['id']}/executions"
        denied = client.post(
            path, json={"runtime": "python", "operation": "test", "approved": False}
        )
        assert denied.status_code == 403
        started = client.post(
            path, json={"runtime": "python", "operation": "test", "approved": True}
        )
        assert started.status_code == 202
        record = started.json()
        cross_project_cancel = client.post(
            f"/api/v1/projects/not-this-project/executions/{record['id']}/cancel"
        )
        assert cross_project_cancel.status_code == 404
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            status = client.get(f"{path}/{record['id']}").json()
            if status["status"] in {"cleaned", "failed", "cleanup_failed"}:
                break
            time.sleep(0.01)
        assert status["status"] == "cleaned"
        assert status["exit_code"] == 0
        assert "checks passed" in status["logs"]
        assert status["cost_estimate_usd"] > 0
        assert provider.sandboxes[0].destroyed
        assert len(provider.sandboxes[0].uploaded) == 3
        assert not any("project_summary" in name for name, _ in provider.sandboxes[0].uploaded)
        assert "PYTHONPATH=source python3 -m pytest -q tests" in provider.sandboxes[0].commands[-1]

        ProjectService(settings).write_file(
            project["id"], "source/package.json", '{"scripts":{"build":"vite build"}}'
        )
        ProjectService(settings).write_file(project["id"], "source/package-lock.json", "{}")
        node_build = client.post(
            path, json={"runtime": "node", "operation": "build", "approved": True}
        )
        assert node_build.status_code == 202
        node_id = node_build.json()["id"]
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            node_status = client.get(f"{path}/{node_id}").json()
            if node_status["status"] in {"cleaned", "failed", "cleanup_failed"}:
                break
            time.sleep(0.01)
        assert node_status["status"] == "cleaned"
        assert node_status["artifact_available"] is True
        artifact = client.get(f"{path}/{node_id}/artifacts")
        assert artifact.status_code == 200
        assert artifact.content == b"artifact"
        assert provider.sandboxes[1].destroyed
    database.dispose()


def test_node_test_rejects_missing_lockfile_and_test_script() -> None:
    with pytest.raises(ExecutionError, match="lockfile"):
        operation_plan("node", "test", {"source/package.json": b'{"scripts":{"test":"vitest"}}'})
    with pytest.raises(ExecutionError, match="test script"):
        operation_plan(
            "node", "test", {"source/package.json": b"{}", "source/package-lock.json": b"{}"}
        )
