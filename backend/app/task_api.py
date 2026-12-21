"""Versioned task creation, inspection, control and progress APIs."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent_runtime import AgentRuntime, TaskCreate, TaskRuntimeError, UserInput
from app.chat import ProviderFailure
from app.costs import budget_snapshot
from app.models import (
    AgentTask,
    Conversation,
    TaskEvent,
    TaskStep,
    TaskStepDependency,
    ToolApproval,
)
from app.provider_runtime import ProviderRegistry

router = APIRouter(prefix="/api/v1/tasks", tags=["tasks"])


class ReconcileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resolution: Literal["confirmed_completed", "confirmed_not_completed"]
    evidence: str = Field(min_length=10, max_length=500)


class TaskAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["pause", "resume", "cancel"]


def _runtime(request: Request) -> AgentRuntime:
    return request.app.state.agent_runtime


def _task_detail(session: Session, task: AgentTask) -> dict[str, object]:
    steps = list(
        session.scalars(
            select(TaskStep).where(TaskStep.task_id == task.id).order_by(TaskStep.ordinal)
        )
    )
    dependencies: dict[str, list[str]] = {}
    for step in steps:
        dependencies[step.id] = list(
            session.scalars(
                select(TaskStepDependency.depends_on_step_id).where(
                    TaskStepDependency.step_id == step.id
                )
            )
        )
    approvals = {
        approval.id: approval
        for approval in session.scalars(select(ToolApproval).where(ToolApproval.task_id == task.id))
    }
    events = list(
        session.scalars(
            select(TaskEvent).where(TaskEvent.task_id == task.id).order_by(TaskEvent.id)
        )
    )
    return {
        "id": task.id,
        "conversation_id": task.conversation_id,
        "request": task.request_text,
        "model_id": task.model_id,
        "status": task.status,
        "current_operation": task.current_operation,
        "result_summary": task.result_summary,
        "pending_question": task.pending_question,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
        "completed_at": task.completed_at,
        "steps": [
            {
                "id": step.id,
                "ordinal": step.ordinal,
                "title": step.title,
                "description": step.description,
                "tool_name": step.tool_name,
                "status": step.status,
                "attempts": step.attempts,
                "result_summary": step.result_summary,
                "error_code": step.error_code,
                "error_message": step.error_message,
                "verified": step.verified,
                "depends_on": dependencies[step.id],
                "approval": (
                    {
                        "id": approvals[step.approval_id].id,
                        "summary": approvals[step.approval_id].summary,
                        "status": approvals[step.approval_id].status,
                        "expires_at": approvals[step.approval_id].expires_at,
                    }
                    if step.approval_id in approvals
                    else None
                ),
            }
            for step in steps
        ],
        "events": [
            {
                "id": event.id,
                "event_type": event.event_type,
                "message": event.message,
                "step_id": event.step_id,
                "created_at": event.created_at,
            }
            for event in events
        ],
    }


def _raise_runtime_error(error: TaskRuntimeError) -> None:
    status_code = 404 if error.code == "task_not_found" else 409
    raise HTTPException(
        status_code=status_code, detail={"code": error.code, "message": error.message}
    ) from None


@router.post("", status_code=202)
async def create_task(payload: TaskCreate, request: Request) -> dict[str, object]:
    settings = request.app.state.settings
    database = request.app.state.database
    session = database.session_factory()
    try:
        budget = budget_snapshot(session)
        if not budget.get("configured"):
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "budget_not_configured",
                    "message": (
                        "Set positive daily, monthly, and per-task budgets before paid tasks."
                    ),
                },
            )
        try:
            ProviderRegistry(database, settings).resolve_choice(
                payload.model_id,
                role="planning",
                complexity_text=payload.request,
                require_tools=True,
            )
        except ProviderFailure as exc:
            status_code = 503 if exc.code == "provider_not_configured" else 422
            raise HTTPException(
                status_code=status_code,
                detail={"code": exc.code, "message": exc.message},
            ) from None
        if payload.conversation_id:
            conversation = session.get(Conversation, payload.conversation_id)
            if conversation is None:
                raise HTTPException(
                    status_code=404,
                    detail={
                        "code": "conversation_not_found",
                        "message": "The conversation was not found.",
                    },
                )
        task = _runtime(request).create(payload.request, payload.model_id, payload.conversation_id)
        response = _task_detail(session, session.get(AgentTask, task.id))
    finally:
        session.close()
    _runtime(request).start(task.id)
    return response


@router.get("")
def list_tasks(
    request: Request,
    conversation_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> dict[str, object]:
    session = request.app.state.database.session_factory()
    try:
        query = select(AgentTask).order_by(AgentTask.updated_at.desc(), AgentTask.id.desc())
        if conversation_id:
            query = query.where(AgentTask.conversation_id == str(conversation_id))
        rows = list(session.scalars(query.offset(offset).limit(limit + 1)))
        return {
            "items": [
                {
                    "id": task.id,
                    "conversation_id": task.conversation_id,
                    "request": task.request_text,
                    "model_id": task.model_id,
                    "status": task.status,
                    "current_operation": task.current_operation,
                    "created_at": task.created_at,
                    "updated_at": task.updated_at,
                }
                for task in rows[:limit]
            ],
            "limit": limit,
            "offset": offset,
            "has_more": len(rows) > limit,
        }
    finally:
        session.close()


@router.get("/{task_id}")
def get_task(task_id: UUID, request: Request) -> dict[str, object]:
    session = request.app.state.database.session_factory()
    try:
        task = session.get(AgentTask, str(task_id))
        if task is None:
            raise HTTPException(
                status_code=404,
                detail={"code": "task_not_found", "message": "The task was not found."},
            )
        return _task_detail(session, task)
    finally:
        session.close()


@router.post("/{task_id}/actions")
async def task_action(task_id: UUID, payload: TaskAction, request: Request) -> dict[str, str]:
    runtime = _runtime(request)
    try:
        if payload.action == "cancel":
            runtime.request_cancel(str(task_id))
        elif payload.action == "pause":
            runtime.set_paused(str(task_id), True)
        else:
            runtime.set_paused(str(task_id), False)
    except TaskRuntimeError as exc:
        _raise_runtime_error(exc)
    return {"status": "accepted"}


@router.post("/{task_id}/input")
async def provide_task_input(task_id: UUID, payload: UserInput, request: Request) -> dict[str, str]:
    try:
        _runtime(request).submit_input(str(task_id), payload.response)
    except TaskRuntimeError as exc:
        _raise_runtime_error(exc)
    return {"status": "accepted"}


@router.post("/{task_id}/reconcile")
async def reconcile_task(
    task_id: UUID, payload: ReconcileRequest, request: Request
) -> dict[str, str]:
    if len(payload.evidence.strip()) < 10 or "api_key" in payload.evidence.lower():
        raise HTTPException(
            status_code=422,
            detail={
                "code": "invalid_evidence",
                "message": (
                    "Provide a short description of what you inspected; do not include credentials."
                ),
            },
        )
    try:
        _runtime(request).reconcile(str(task_id), payload.resolution, payload.evidence.strip())
    except TaskRuntimeError as exc:
        _raise_runtime_error(exc)
    return {"status": "accepted"}


@router.get("/{task_id}/events")
def task_events(
    task_id: UUID,
    request: Request,
    after_id: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, object]:
    session = request.app.state.database.session_factory()
    try:
        if session.get(AgentTask, str(task_id)) is None:
            raise HTTPException(
                status_code=404,
                detail={"code": "task_not_found", "message": "The task was not found."},
            )
        events = list(
            session.scalars(
                select(TaskEvent)
                .where(TaskEvent.task_id == str(task_id), TaskEvent.id > after_id)
                .order_by(TaskEvent.id)
                .limit(200)
            )
        )
        return {
            "items": [
                {
                    "id": event.id,
                    "event_type": event.event_type,
                    "message": event.message,
                    "step_id": event.step_id,
                    "created_at": event.created_at,
                }
                for event in events
            ]
        }
    finally:
        session.close()
