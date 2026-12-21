"""Deterministic acceptance coverage for the durable bounded agent runtime."""

from __future__ import annotations

import asyncio
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from app.chat import ProviderFunctionCall, ProviderToolResponse, TokenUsage
from app.config import ApprovedWorkspace, Settings
from app.database import Database
from app.main import create_app
from app.models import AgentTask, TaskCheckpoint, TaskStep, ToolApproval
from app.tools import StrictInput, ToolDefinition, ToolRegistry
from fastapi.testclient import TestClient
from pydantic import BaseModel, SecretStr
from sqlalchemy import select


def plan_call(
    steps: list[dict[str, Any]] | None = None, question: str | None = None
) -> ProviderToolResponse:
    args = json.dumps({"steps": steps or [], "question": question})
    return ProviderToolResponse(
        text="",
        calls=(ProviderFunctionCall("plan-1", "submit_agent_plan", args),),
        usage=TokenUsage(input_tokens=10, output_tokens=5),
    )


def calc_step(key: str, expression: str, depends_on: list[str] | None = None) -> dict[str, Any]:
    return {
        "key": key,
        "title": f"Calculate {expression}",
        "description": f"Evaluate {expression} using the registered calculator.",
        "tool_name": "calculator",
        "arguments_json": json.dumps({"expression": expression}),
        "depends_on": depends_on or [],
    }


class FakePlanner:
    def __init__(self, responses: list[ProviderToolResponse], *, delay: float = 0) -> None:
        self.responses = iter(responses)
        self.delay = delay

    async def complete_with_tools(self, _input, _model, tools):
        assert tools[0]["name"] == "submit_agent_plan"
        if self.delay:
            await asyncio.sleep(self.delay)
        return next(self.responses)

    async def close(self) -> None:
        return None


def make_client(
    database: Database,
    *,
    planner: FakePlanner,
    workspaces: list[ApprovedWorkspace] | None = None,
    registry_factory=None,
) -> TestClient:
    settings = Settings(
        environment="test",
        log_level="WARNING",
        data_dir=database.data_dir,
        openai_api_key=SecretStr("test-only-key"),
        approved_workspaces=workspaces or [],
    )
    app = create_app(settings, database)
    app.state.agent_runtime.provider_factory = lambda _key: planner
    if registry_factory is not None:
        app.state.agent_runtime.registry_factory = registry_factory
    return TestClient(app)


def wait_for_status(
    client: TestClient, task_id: str, expected: set[str], timeout: float = 4.0
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    latest: dict[str, Any] = {}
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/tasks/{task_id}")
        assert response.status_code == 200
        latest = response.json()
        if latest["status"] in expected:
            return latest
        time.sleep(0.02)
    raise AssertionError(f"Task did not reach {expected}; last state was {latest.get('status')}.")


def test_approved_multistep_plan_executes_dependencies_and_only_verified_summary(
    database: Database,
) -> None:
    planner = FakePlanner(
        [plan_call([calc_step("first", "2+2"), calc_step("second", "3*3", ["first"])])]
    )
    with make_client(database, planner=planner) as client:
        created = client.post(
            "/api/v1/tasks",
            json={"request": "Calculate two results in order", "model_id": "gpt-6-luna"},
        )
        assert created.status_code == 202
        task_id = created.json()["id"]
        task = wait_for_status(client, task_id, {"completed", "failed"})
        assert task["status"] == "completed", task
        assert [step["status"] for step in task["steps"]] == ["succeeded", "succeeded"]
        assert all(step["verified"] for step in task["steps"])
        assert "Calculate 2+2" in task["result_summary"]
        assert "unverified" not in task["result_summary"].lower()
        assert [step["ordinal"] for step in task["steps"]] == [0, 1]
        assert any(event["event_type"] == "completed" for event in task["events"])


def test_write_approval_wait_is_durable_and_bound_to_task_step(
    tmp_path: Path, database: Database
) -> None:
    workspace_path = tmp_path / "approved"
    workspace_path.mkdir()
    workspace = ApprovedWorkspace(
        id="approved", name="Approved test folder", path=workspace_path, permissions={"write"}
    )
    write_step = {
        "key": "write",
        "title": "Create a note",
        "description": "Create the requested new text note.",
        "tool_name": "workspace_create_file",
        "arguments_json": json.dumps(
            {"workspace_id": "approved", "path": "note.txt", "content": "Verified note."}
        ),
        "depends_on": [],
    }
    planner = FakePlanner([plan_call([write_step])])
    with make_client(database, planner=planner, workspaces=[workspace]) as client:
        created = client.post(
            "/api/v1/tasks",
            json={"request": "Create a note in the approved folder", "model_id": "gpt-6-luna"},
        )
        task_id = created.json()["id"]
        waiting = wait_for_status(client, task_id, {"waiting_for_approval", "failed"})
        assert waiting["status"] == "waiting_for_approval", waiting
        approval = waiting["steps"][0]["approval"]
        assert approval and approval["status"] == "pending"
        session = database.session_factory()
        try:
            record = session.get(ToolApproval, approval["id"])
            assert record is not None
            assert record.task_id == task_id
            assert record.task_step_id == waiting["steps"][0]["id"]
        finally:
            session.close()
    # A process restart leaves both the approval and task/step wait intact.
    with make_client(database, planner=FakePlanner([]), workspaces=[workspace]) as client:
        restored = client.get(f"/api/v1/tasks/{task_id}").json()
        assert restored["status"] == "waiting_for_approval"
        assert restored["steps"][0]["approval"]["status"] == "pending"
        decision = client.post(
            f"/api/v1/tool-approvals/{approval['id']}/decision", json={"decision": "approve"}
        )
        assert decision.status_code == 200
        completed = wait_for_status(client, task_id, {"completed", "failed"})
        assert completed["status"] == "completed", completed
        assert (workspace_path / "note.txt").read_text() == "Verified note."


def test_user_input_wait_is_persisted_and_resumed(database: Database) -> None:
    planner = FakePlanner(
        [
            plan_call(question="Which arithmetic expression should I calculate?"),
            plan_call([calc_step("answer", "7*6")]),
        ]
    )
    with make_client(database, planner=planner) as client:
        task_id = client.post(
            "/api/v1/tasks", json={"request": "Calculate the answer", "model_id": "gpt-6-luna"}
        ).json()["id"]
        waiting = wait_for_status(client, task_id, {"waiting_for_input", "failed"})
        assert waiting["status"] == "waiting_for_input"
        assert waiting["pending_question"] == "Which arithmetic expression should I calculate?"
        response = client.post(f"/api/v1/tasks/{task_id}/input", json={"response": "7 times 6"})
        assert response.status_code == 200
        completed = wait_for_status(client, task_id, {"completed", "failed"})
        assert completed["status"] == "completed", completed


def test_cancellation_is_observed_during_planning(database: Database) -> None:
    planner = FakePlanner([plan_call([calc_step("one", "1+1")])], delay=0.1)
    with make_client(database, planner=planner) as client:
        task_id = client.post(
            "/api/v1/tasks", json={"request": "Calculate one plus one", "model_id": "gpt-6-luna"}
        ).json()["id"]
        canceled = client.post(f"/api/v1/tasks/{task_id}/actions", json={"action": "cancel"})
        assert canceled.status_code == 200
        task = wait_for_status(client, task_id, {"canceled", "completed", "failed"})
        assert task["status"] == "canceled"


def test_ambiguous_write_is_reconciliation_required_and_never_replayed(
    tmp_path: Path, database: Database
) -> None:
    task_id = str(uuid4())
    step_id = str(uuid4())
    workspace_path = tmp_path / "recovery-workspace"
    workspace_path.mkdir()
    workspace = ApprovedWorkspace(
        id="approved", name="Recovery workspace", path=workspace_path, permissions={"write"}
    )
    now = datetime.now(UTC)
    arguments = {"workspace_id": "approved", "path": "recovered.txt", "content": "Recovery test"}
    from app.tools import create_tool_registry

    action_hash = create_tool_registry().prepare("workspace_create_file", arguments).action_hash
    database.migrate()
    session = database.session_factory()
    try:
        session.add(
            AgentTask(
                id=task_id,
                conversation_id=None,
                request_text="Create a file",
                model_id="gpt-6-luna",
                status="running",
                current_operation="Create a file",
                result_summary=None,
                pending_question=None,
                input_response=None,
                created_at=now,
                updated_at=now,
            )
        )
        session.flush()
        session.add(
            TaskStep(
                id=step_id,
                task_id=task_id,
                ordinal=0,
                title="Create file",
                description="Write a file",
                tool_name="workspace_create_file",
                arguments_json=json.dumps(arguments),
                status="running",
                attempts=1,
                action_hash=action_hash,
                approval_id=None,
                result_summary=None,
                error_code=None,
                error_message=None,
                verified=False,
                created_at=now,
                updated_at=now,
            )
        )
        session.flush()
        session.add(
            TaskCheckpoint(
                id="checkpoint-recovery",
                task_id=task_id,
                step_id=step_id,
                action_hash=action_hash,
                state="intent",
                created_at=now,
                updated_at=now,
            )
        )
        session.commit()
    finally:
        session.close()
    with make_client(database, planner=FakePlanner([]), workspaces=[workspace]) as client:
        task = client.get(f"/api/v1/tasks/{task_id}").json()
        assert task["status"] == "reconciliation_required"
        assert task["steps"][0]["status"] == "reconciliation_required"
        assert "uncertain" in task["steps"][0]["error_message"]
        result = client.post(
            f"/api/v1/tasks/{task_id}/reconcile",
            json={
                "resolution": "confirmed_not_completed",
                "evidence": "I checked the folder and the file is absent.",
            },
        )
        assert result.status_code == 200
        resumed = wait_for_status(client, task_id, {"waiting_for_approval", "failed"})
        assert resumed["status"] == "waiting_for_approval"
        assert resumed["steps"][0]["approval"]["status"] == "pending"
        session = database.session_factory()
        try:
            checkpoints = list(
                session.scalars(select(TaskCheckpoint).where(TaskCheckpoint.task_id == task_id))
            )
            assert any(item.state == "failed" for item in checkpoints)
        finally:
            session.close()


def test_repeated_action_stops_before_duplicate_dispatch(database: Database) -> None:
    planner = FakePlanner([plan_call([calc_step("one", "2+2"), calc_step("two", "2+2")])])
    with make_client(database, planner=planner) as client:
        task_id = client.post(
            "/api/v1/tasks",
            json={"request": "Calculate the same expression twice", "model_id": "gpt-6-luna"},
        ).json()["id"]
        task = wait_for_status(client, task_id, {"failed", "completed"})
        assert task["status"] == "failed"
        assert task["steps"][0]["status"] == "succeeded"
        assert task["steps"][1]["error_code"] == "repeated_action"


def test_task_history_and_events_survive_runtime_restart(database: Database) -> None:
    with make_client(
        database, planner=FakePlanner([plan_call([calc_step("one", "5+5")])])
    ) as client:
        task_id = client.post(
            "/api/v1/tasks", json={"request": "Calculate five plus five", "model_id": "gpt-6-luna"}
        ).json()["id"]
        completed = wait_for_status(client, task_id, {"completed", "failed"})
        assert completed["status"] == "completed"
    with make_client(database, planner=FakePlanner([])) as client:
        restored = client.get(f"/api/v1/tasks/{task_id}").json()
        events = client.get(f"/api/v1/tasks/{task_id}/events?after_id=0").json()["items"]
        assert restored["status"] == "completed"
        assert restored["steps"][0]["verified"] is True
        assert events


def test_pause_and_resume_stop_between_planning_and_execution(database: Database) -> None:
    planner = FakePlanner([plan_call([calc_step("one", "8+1")])], delay=0.2)
    with make_client(database, planner=planner) as client:
        task_id = client.post(
            "/api/v1/tasks",
            json={"request": "Calculate eight plus one", "model_id": "gpt-6-luna"},
        ).json()["id"]
        wait_for_status(client, task_id, {"planning", "running"})
        paused = client.post(f"/api/v1/tasks/{task_id}/actions", json={"action": "pause"})
        assert paused.status_code == 200
        time.sleep(0.25)
        assert client.get(f"/api/v1/tasks/{task_id}").json()["status"] == "paused"
        resumed = client.post(f"/api/v1/tasks/{task_id}/actions", json={"action": "resume"})
        assert resumed.status_code == 200
        task = wait_for_status(client, task_id, {"completed", "failed"})
        assert task["status"] == "completed", task


def test_read_only_failures_stop_at_fixed_retry_limit_with_visible_details(
    database: Database,
) -> None:
    class ToolOutput(BaseModel):
        value: int

    def controlled_failure(_arguments, _context):
        raise OSError("controlled fake failure")

    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="controlled_failure",
            description="A test-only controlled failure.",
            input_model=StrictInput,
            output_model=ToolOutput,
            risk="read_only",
            permission_requirements=(),
            timeout_seconds=1,
            handler=controlled_failure,
            summarize=lambda _arguments, _context: "Run the controlled test operation",
        )
    )
    step = {
        "key": "failing",
        "title": "Run a controlled operation",
        "description": "Exercise the bounded retry rule.",
        "tool_name": "controlled_failure",
        "arguments_json": "{}",
        "depends_on": [],
    }
    with make_client(
        database,
        planner=FakePlanner([plan_call([step])]),
        registry_factory=lambda _settings: registry,
    ) as client:
        task_id = client.post(
            "/api/v1/tasks",
            json={"request": "Run the controlled operation", "model_id": "gpt-6-luna"},
        ).json()["id"]
        task = wait_for_status(client, task_id, {"failed", "completed"})
        assert task["status"] == "failed"
        assert task["steps"][0]["attempts"] == 2
        assert task["steps"][0]["error_code"] == "tool_execution_failed"
        assert task["steps"][0]["error_message"] == "The tool could not complete this operation."
        assert sum(event["event_type"] == "step_retry" for event in task["events"]) == 1


def test_runtime_rejects_invalid_dependency_cycle() -> None:
    from app.agent_runtime import AgentPlan, AgentRuntime

    plan = AgentPlan.model_validate(
        {
            "steps": [
                calc_step("a", "1+1", ["b"]),
                calc_step("b", "2+2", ["a"]),
            ],
            "question": None,
        }
    )
    with pytest.raises(Exception, match="dependency cycle"):
        AgentRuntime._assert_acyclic(plan)
