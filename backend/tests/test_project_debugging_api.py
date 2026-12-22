"""End-to-end local tests for proposal-only, snapshot-backed repair workflows."""

from __future__ import annotations

import io
import json
import zipfile
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from app.chat import ProviderFunctionCall, ProviderToolResponse, TokenUsage
from app.project_execution import ExecutionRecord, ExecutionService
from app.projects import ProjectError, ProjectService
from app.provider_runtime import ProviderRegistry


class RepairProvider:
    choice = type("Choice", (), {"model_id": "fake-debugger"})()

    def __init__(self, path: str, content: str) -> None:
        self.path = path
        self.content = content
        self.closed = False

    async def complete_with_tools(
        self, inputs: Any, model: str, tools: Any
    ) -> ProviderToolResponse:
        assert "untrusted evidence" in inputs[0]["content"]
        assert tools[0]["name"] == "submit_repair_patch"
        return ProviderToolResponse(
            text="",
            calls=(
                ProviderFunctionCall(
                    "repair",
                    "submit_repair_patch",
                    json.dumps(
                        {
                            "diagnosis": "The addition helper uses subtraction.",
                            "files": [
                                {
                                    "path": self.path,
                                    "purpose": "Implement addition rather than subtraction.",
                                    "content": self.content,
                                }
                            ],
                        }
                    ),
                ),
            ),
            usage=TokenUsage(input_tokens=10, output_tokens=20),
        )

    async def close(self) -> None:
        self.closed = True


def _execution(
    project_id: str,
    *,
    status: str = "failed",
    operation: str = "test",
    logs: str = 'File "source/math_utils.py", line 2\nAssertionError: 3 != -1',
    error: str | None = "Remote command exited with status 1.",
    exit_code: int | None = 1,
    created_at: str | None = None,
) -> ExecutionRecord:
    now = datetime.now(UTC)
    return ExecutionRecord(
        id=str(uuid4()),
        project_id=project_id,
        runtime="python",
        operation=operation,
        status=status,
        created_at=created_at or now.isoformat(),
        expires_at=(now + timedelta(minutes=10)).isoformat(),
        cost_estimate_usd=0.01815,
        logs=logs,
        error=error,
        exit_code=exit_code,
    )


def _project(client) -> str:
    project = client.post("/api/v1/projects", json={"name": "Repair demo"}).json()
    service = ProjectService(client.app.state.settings)
    service.write_file(project["id"], "source/math_utils.py", "def add(a, b):\n    return a - b\n")
    service.write_file(project["id"], "source/requirements.txt", "pytest==8.0\n")
    service.write_file(
        project["id"], "tests/test_math.py", "def test_add(): assert add(1, 2) == 3\n"
    )
    return project["id"]


def test_repair_proposal_review_apply_snapshot_and_test_validation(client, monkeypatch) -> None:
    project_id = _project(client)
    service = ExecutionService(client.app.state.settings, provider_factory=lambda: object())
    client.app.state.project_execution_service = service
    failed = _execution(project_id)
    service._records[failed.id] = failed
    fixed = "def add(a, b):\n    return a + b\n"
    provider = RepairProvider("source/math_utils.py", fixed)
    monkeypatch.setattr(ProviderRegistry, "create", lambda *args, **kwargs: provider)

    proposed = client.post(
        f"/api/v1/projects/{project_id}/debug/propose",
        json={"execution_id": failed.id},
    )
    assert proposed.status_code == 200, proposed.text
    proposal = proposed.json()
    assert proposal["failure"]["category"] == "test_assertion_failure"
    assert proposal["files"][0]["path"] == "source/math_utils.py"
    assert proposal["attempt"]["attempt_number"] == 1
    reused = client.post(
        f"/api/v1/projects/{project_id}/debug/propose", json={"execution_id": failed.id}
    )
    assert reused.status_code == 409
    assert reused.json()["detail"]["code"] == "debug_execution_reused"
    assert provider.closed
    assert (
        ProjectService(client.app.state.settings)
        .read_file(project_id, "source/math_utils.py")["content"]
        .endswith("a - b\n")
    )

    attempt_id = proposal["attempt"]["attempt_id"]
    denied = client.post(
        f"/api/v1/projects/{project_id}/debug/apply",
        json={"attempt_id": attempt_id, "approved": False, "files": proposal["files"]},
    )
    assert denied.status_code == 403
    applied = client.post(
        f"/api/v1/projects/{project_id}/debug/apply",
        json={"attempt_id": attempt_id, "approved": True, "files": proposal["files"]},
    )
    assert applied.status_code == 200, applied.text
    snapshot_id = applied.json()["snapshot_id"]
    assert snapshot_id
    projects = ProjectService(client.app.state.settings)
    assert projects.read_file(project_id, "source/math_utils.py")["content"] == fixed
    assert any(item["id"] == snapshot_id for item in projects.list_snapshots(project_id))
    with zipfile.ZipFile(io.BytesIO(projects.export_zip(project_id))) as archive:
        assert "debug_history.json" not in archive.namelist()
    assert projects.read_file(project_id, "tests/test_math.py")["content"].startswith(
        "def test_add"
    )
    projects.restore_snapshot(project_id, snapshot_id)
    assert projects.read_file(project_id, "source/math_utils.py")["content"].endswith("a - b\n")
    projects.write_file(project_id, "source/math_utils.py", fixed)

    passing = _execution(
        project_id,
        status="cleaned",
        logs="2 passed",
        error=None,
        exit_code=0,
        created_at=(datetime.now(UTC) + timedelta(seconds=1)).isoformat(),
    )
    service._records[passing.id] = passing
    validation = client.post(
        f"/api/v1/projects/{project_id}/debug/validate",
        json={"attempt_id": attempt_id, "execution_id": passing.id},
    )
    assert validation.status_code == 200, validation.text
    assert validation.json()["all_checks_passed"] is True
    assert validation.json()["verification_status"] == "verified"


def test_debug_api_rejects_cross_project_execution_and_unapproved_apply(
    client, monkeypatch
) -> None:
    project_id = _project(client)
    service = ExecutionService(client.app.state.settings, provider_factory=lambda: object())
    client.app.state.project_execution_service = service
    failed = _execution(project_id)
    service._records[failed.id] = failed
    provider = RepairProvider("source/math_utils.py", "def add(a, b): return a + b\n")
    monkeypatch.setattr(ProviderRegistry, "create", lambda *args, **kwargs: provider)
    foreign = client.post(
        "/api/v1/projects/not-the-owner/debug/propose", json={"execution_id": failed.id}
    )
    assert foreign.status_code == 404
    assert provider.closed is False


def test_unchanged_failure_is_reported_and_identical_patch_is_rejected(client, monkeypatch) -> None:
    project_id = _project(client)
    service = ExecutionService(client.app.state.settings, provider_factory=lambda: object())
    client.app.state.project_execution_service = service
    failed = _execution(project_id)
    service._records[failed.id] = failed
    provider = RepairProvider("source/math_utils.py", "def add(a, b):\n    return a + b\n")
    monkeypatch.setattr(ProviderRegistry, "create", lambda *args, **kwargs: provider)
    route = f"/api/v1/projects/{project_id}/debug/propose"
    proposal = client.post(route, json={"execution_id": failed.id}).json()
    repeated = _execution(project_id)
    service._records[repeated.id] = repeated
    duplicate = client.post(route, json={"execution_id": repeated.id})
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "repeated_repair"

    applied = client.post(
        f"/api/v1/projects/{project_id}/debug/apply",
        json={
            "attempt_id": proposal["attempt"]["attempt_id"],
            "approved": True,
            "files": proposal["files"],
        },
    )
    assert applied.status_code == 200

    unchanged = _execution(
        project_id, created_at=(datetime.now(UTC) + timedelta(seconds=1)).isoformat()
    )
    service._records[unchanged.id] = unchanged
    report = client.post(
        f"/api/v1/projects/{project_id}/debug/validate",
        json={"attempt_id": proposal["attempt"]["attempt_id"], "execution_id": unchanged.id},
    )
    assert report.status_code == 200
    assert report.json()["unchanged_failure"] is True
    assert report.json()["all_checks_passed"] is False


def test_build_repair_requires_build_and_available_regression_tests(client, monkeypatch) -> None:
    project_id = _project(client)
    service = ExecutionService(client.app.state.settings, provider_factory=lambda: object())
    client.app.state.project_execution_service = service
    failed = _execution(project_id, operation="build", logs="SyntaxError in source/math_utils.py")
    service._records[failed.id] = failed
    provider = RepairProvider("source/math_utils.py", "def add(a, b):\n    return a + b\n")
    monkeypatch.setattr(ProviderRegistry, "create", lambda *args, **kwargs: provider)
    proposal = client.post(
        f"/api/v1/projects/{project_id}/debug/propose", json={"execution_id": failed.id}
    )
    assert proposal.status_code == 200
    assert set(proposal.json()["attempt"]["expected_checks"]) == {"build", "test"}


def test_repair_attempt_limit_is_persisted_and_fail_closed(client) -> None:
    project_id = _project(client)
    projects = ProjectService(client.app.state.settings)
    first_id = str(uuid4())
    projects.begin_debug_attempt(
        project_id,
        attempt_id=first_id,
        execution_id=str(uuid4()),
        signature="a" * 64,
        category="syntax_or_parse_error",
        operation="build",
        runtime="python",
        expected_checks=["build", "test"],
        max_attempts=1,
    )
    assert projects.debug_history(project_id)[0]["attempt_number"] == 1
    with pytest.raises(ProjectError, match="repair limit"):
        projects.begin_debug_attempt(
            project_id,
            attempt_id=str(uuid4()),
            execution_id=str(uuid4()),
            signature="a" * 64,
            category="syntax_or_parse_error",
            operation="build",
            runtime="python",
            expected_checks=["build", "test"],
            max_attempts=1,
        )
