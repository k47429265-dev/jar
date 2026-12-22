"""Bounded, durable single-agent task planning and execution runtime."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.chat import ProviderFailure
from app.config import Settings
from app.costs import UsageScope
from app.database import Database
from app.models import (
    AgentRun,
    AgentTask,
    TaskCheckpoint,
    TaskEvent,
    TaskStep,
    TaskStepDependency,
    ToolApproval,
)
from app.projects import ProjectService
from app.provider_runtime import ProviderRegistry
from app.schemas import contains_credential_like_value
from app.tool_permissions import ApprovalService, record_tool_outcome
from app.tools import (
    ApprovalGrant,
    ProjectCatalog,
    ToolContext,
    ToolRegistry,
    ToolRequestError,
    create_tool_registry,
)

logger = logging.getLogger("jarvis.agent")
MAX_PLAN_STEPS = 12
MAX_RUN_ITERATIONS = 24
MAX_PLANNING_ATTEMPTS = 2
MAX_STEP_ATTEMPTS = 2
MAX_TASK_REQUEST = 20_000


class TaskState(StrEnum):
    QUEUED = "queued"
    PLANNING = "planning"
    RUNNING = "running"
    PAUSED = "paused"
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    WAITING_FOR_INPUT = "waiting_for_input"
    VERIFYING = "verifying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCEL_REQUESTED = "cancel_requested"
    CANCELED = "canceled"
    RECONCILIATION_REQUIRED = "reconciliation_required"


_ALLOWED_TRANSITIONS: dict[TaskState, frozenset[TaskState]] = {
    TaskState.QUEUED: frozenset(
        {TaskState.PLANNING, TaskState.RUNNING, TaskState.CANCELED, TaskState.FAILED}
    ),
    TaskState.PLANNING: frozenset(
        {
            TaskState.RUNNING,
            TaskState.WAITING_FOR_INPUT,
            TaskState.CANCEL_REQUESTED,
            TaskState.FAILED,
            TaskState.PAUSED,
        }
    ),
    TaskState.RUNNING: frozenset(
        {
            TaskState.PAUSED,
            TaskState.WAITING_FOR_APPROVAL,
            TaskState.WAITING_FOR_INPUT,
            TaskState.VERIFYING,
            TaskState.CANCEL_REQUESTED,
            TaskState.FAILED,
            TaskState.RECONCILIATION_REQUIRED,
        }
    ),
    TaskState.PAUSED: frozenset(
        {TaskState.RUNNING, TaskState.CANCEL_REQUESTED, TaskState.CANCELED}
    ),
    TaskState.WAITING_FOR_APPROVAL: frozenset(
        {
            TaskState.RUNNING,
            TaskState.PAUSED,
            TaskState.CANCEL_REQUESTED,
            TaskState.FAILED,
            TaskState.RECONCILIATION_REQUIRED,
        }
    ),
    TaskState.WAITING_FOR_INPUT: frozenset(
        {TaskState.PLANNING, TaskState.CANCEL_REQUESTED, TaskState.CANCELED}
    ),
    TaskState.VERIFYING: frozenset(
        {TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCEL_REQUESTED}
    ),
    TaskState.CANCEL_REQUESTED: frozenset({TaskState.CANCELED, TaskState.RECONCILIATION_REQUIRED}),
    TaskState.COMPLETED: frozenset(),
    TaskState.FAILED: frozenset(),
    TaskState.CANCELED: frozenset(),
    TaskState.RECONCILIATION_REQUIRED: frozenset(),
}


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class PlannedStep(StrictModel):
    key: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,31}$")
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=500)
    tool_name: str = Field(pattern=r"^[a-z][a-z0-9_]{1,63}$")
    arguments_json: str = Field(min_length=2, max_length=40_000)
    depends_on: list[str] = Field(max_length=MAX_PLAN_STEPS)


class AgentPlan(StrictModel):
    steps: list[PlannedStep] = Field(max_length=MAX_PLAN_STEPS)
    question: str | None = Field(max_length=500)


class TaskCreate(StrictModel):
    request: str = Field(min_length=1, max_length=MAX_TASK_REQUEST)
    model_id: str = Field(min_length=1, max_length=120)
    conversation_id: str | None = Field(default=None, max_length=36)

    @field_validator("request")
    @classmethod
    def safe_request(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized or contains_credential_like_value(normalized):
            raise ValueError("Task request content is not accepted.")
        return normalized


class UserInput(StrictModel):
    response: str = Field(min_length=1, max_length=MAX_TASK_REQUEST)

    @field_validator("response")
    @classmethod
    def safe_response(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized or contains_credential_like_value(normalized):
            raise ValueError("Task input content is not accepted.")
        return normalized


class TaskRuntimeError(Exception):
    """Safe task state or planning failure."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _now() -> datetime:
    return datetime.now(UTC)


def _safe_event_message(message: str) -> str:
    if contains_credential_like_value(message):
        return "A task event was withheld because it may contain sensitive data."
    return message[:500]


class AgentRuntime:
    """Own task transitions, async provider/tool loop, checkpointing and recovery."""

    def __init__(
        self,
        database: Database,
        settings: Settings,
        *,
        provider_factory: Callable[[str], Any] | None = None,
        registry_factory: Callable[[Settings], ToolRegistry] | None = None,
    ) -> None:
        self.database = database
        self.settings = settings
        self.provider_factory = provider_factory
        self.registry_factory = registry_factory or (
            lambda cfg: create_tool_registry(cfg.enabled_tools)
        )
        self._workers: dict[str, asyncio.Task[None]] = {}
        self._signals: dict[str, asyncio.Event] = {}

    def _session(self) -> Session:
        return self.database.session_factory()

    def _write_event(
        self, task_id: str, event_type: str, message: str, step_id: str | None = None
    ) -> None:
        session = self._session()
        try:
            session.add(
                TaskEvent(
                    task_id=task_id,
                    event_type=event_type[:40],
                    message=_safe_event_message(message),
                    step_id=step_id,
                    created_at=_now(),
                )
            )
            task = session.get(AgentTask, task_id)
            if task is not None:
                task.updated_at = _now()
            session.commit()
        finally:
            session.close()

    def _transition(
        self, task_id: str, new_state: TaskState, *, operation: str | None = None
    ) -> None:
        session = self._session()
        try:
            task = session.get(AgentTask, task_id)
            if task is None:
                raise TaskRuntimeError("task_not_found", "The task was not found.")
            current = TaskState(task.status)
            if current != new_state and new_state not in _ALLOWED_TRANSITIONS[current]:
                raise TaskRuntimeError(
                    "invalid_transition", "The requested task state transition is not allowed."
                )
            task.status = new_state.value
            task.current_operation = operation[:240] if operation else task.current_operation
            task.updated_at = _now()
            if new_state in {
                TaskState.COMPLETED,
                TaskState.FAILED,
                TaskState.CANCELED,
                TaskState.RECONCILIATION_REQUIRED,
            }:
                task.completed_at = _now()
            session.commit()
        finally:
            session.close()
        self._signal(task_id)

    def _signal(self, task_id: str) -> None:
        signal = self._signals.get(task_id)
        if signal:
            signal.set()

    def notify_approval(self, task_id: str | None) -> None:
        """Wake a durable task after an approval decision has been persisted."""
        if not task_id:
            return
        session = self._session()
        try:
            task = session.get(AgentTask, task_id)
            if task and task.status == TaskState.WAITING_FOR_APPROVAL.value:
                task.status = TaskState.RUNNING.value
                task.current_operation = "Approval decision received"
                task.updated_at = _now()
                session.commit()
        finally:
            session.close()
        self._signal(task_id)

    def create(
        self, request_text: str, model_id: str, conversation_id: str | None = None
    ) -> AgentTask:
        now = _now()
        task = AgentTask(
            id=str(uuid4()),
            conversation_id=conversation_id,
            request_text=request_text,
            model_id=model_id,
            status=TaskState.QUEUED.value,
            current_operation="Queued",
            result_summary=None,
            pending_question=None,
            input_response=None,
            created_at=now,
            updated_at=now,
            completed_at=None,
        )
        session = self._session()
        try:
            session.add(task)
            session.commit()
            session.refresh(task)
            task_id = task.id
        finally:
            session.close()
        self._write_event(task_id, "queued", "Task queued for planning.")
        return task

    def start(self, task_id: str) -> None:
        existing = self._workers.get(task_id)
        if existing and not existing.done():
            return
        worker = asyncio.create_task(self._run(task_id), name=f"jarvis-task-{task_id}")
        self._workers[task_id] = worker

    async def shutdown(self) -> None:
        """Checkpoint workers before process shutdown without replaying uncertain writes."""
        session = self._session()
        try:
            running = list(session.scalars(select(TaskStep).where(TaskStep.status == "running")))
            for step in running:
                definition = self.registry_factory(self.settings).get(step.tool_name)
                task = session.get(AgentTask, step.task_id)
                checkpoint = session.scalar(
                    select(TaskCheckpoint).where(
                        TaskCheckpoint.step_id == step.id, TaskCheckpoint.state == "intent"
                    )
                )
                if definition is not None and definition.risk == "read_only":
                    step.status = "pending"
                    if task and task.status in {TaskState.RUNNING.value, TaskState.PLANNING.value}:
                        task.status = TaskState.QUEUED.value
                        task.current_operation = "Queued for safe recovery after shutdown"
                else:
                    step.status = "reconciliation_required"
                    step.error_code = "process_shutdown_during_operation"
                    step.error_message = (
                        "The operation outcome is uncertain after shutdown; "
                        "verify its effect before retrying."
                    )
                    if task:
                        task.status = TaskState.RECONCILIATION_REQUIRED.value
                        task.current_operation = "Reconciliation required after shutdown"
                        task.completed_at = _now()
                if checkpoint:
                    checkpoint.state = (
                        "failed" if step.status == "pending" else "reconciliation_required"
                    )
                    checkpoint.updated_at = _now()
            runs = list(session.scalars(select(AgentRun).where(AgentRun.status == "active")))
            for run in runs:
                run.status = "interrupted"
                run.finished_at = _now()
            session.commit()
        finally:
            session.close()
        workers = [worker for worker in self._workers.values() if not worker.done()]
        for worker in workers:
            worker.cancel()
        if workers:
            await asyncio.gather(*workers, return_exceptions=True)
        self._workers.clear()
        self._signals.clear()

    async def recover(self) -> None:
        """Recover durable tasks; never automatically replay an uncertain write."""
        session = self._session()
        try:
            task_ids = list(
                session.scalars(
                    select(AgentTask.id).where(
                        AgentTask.status.in_(
                            [
                                TaskState.QUEUED.value,
                                TaskState.PLANNING.value,
                                TaskState.RUNNING.value,
                                TaskState.WAITING_FOR_APPROVAL.value,
                                TaskState.WAITING_FOR_INPUT.value,
                                TaskState.CANCEL_REQUESTED.value,
                            ]
                        )
                    )
                )
            )
            active_steps = list(
                session.scalars(select(TaskStep).where(TaskStep.status == "running"))
            )
            for step in active_steps:
                task = session.get(AgentTask, step.task_id)
                definition = self.registry_factory(self.settings).get(step.tool_name)
                if definition is not None and definition.risk == "read_only":
                    step.status = "pending"
                    step.attempts = min(step.attempts, MAX_STEP_ATTEMPTS - 1)
                    if task and task.status in {
                        TaskState.RUNNING.value,
                        TaskState.PLANNING.value,
                    }:
                        task.status = TaskState.QUEUED.value
                else:
                    step.status = "reconciliation_required"
                    step.error_code = "interrupted_operation"
                    step.error_message = (
                        "The operation outcome is uncertain after restart; "
                        "verify its effect before retrying."
                    )
                    if task:
                        task.status = TaskState.RECONCILIATION_REQUIRED.value
                        task.current_operation = "Reconciliation required after restart"
                        task.completed_at = _now()
                checkpoint = session.scalar(
                    select(TaskCheckpoint).where(
                        TaskCheckpoint.step_id == step.id,
                        TaskCheckpoint.state == "intent",
                    )
                )
                if checkpoint:
                    checkpoint.state = (
                        "reconciliation_required"
                        if step.status == "reconciliation_required"
                        else "failed"
                    )
                    checkpoint.updated_at = _now()
            waiting_steps = list(
                session.scalars(
                    select(TaskStep).where(
                        TaskStep.status == "waiting_for_approval",
                        TaskStep.approval_id.is_not(None),
                    )
                )
            )
            for step in waiting_steps:
                approval = session.get(ToolApproval, step.approval_id)
                if approval and approval.status == "consumed":
                    task = session.get(AgentTask, step.task_id)
                    step.status = "reconciliation_required"
                    step.error_code = "approval_consumed_without_checkpoint"
                    step.error_message = (
                        "The approval was consumed before a durable execution checkpoint; "
                        "inspect the operation before retrying."
                    )
                    step.updated_at = _now()
                    if task:
                        task.status = TaskState.RECONCILIATION_REQUIRED.value
                        task.current_operation = (
                            "Reconciliation required after interrupted approval"
                        )
                        task.completed_at = _now()
                        task.updated_at = _now()
            for task_id in task_ids:
                task = session.get(AgentTask, task_id)
                if task and task.status == TaskState.CANCEL_REQUESTED.value:
                    task.status = TaskState.CANCELED.value
                    task.completed_at = _now()
                    task.current_operation = "Canceled"
                elif task and task.status in {TaskState.PLANNING.value, TaskState.RUNNING.value}:
                    task.status = TaskState.QUEUED.value
                    task.current_operation = "Recovered from restart"
                run = session.scalar(
                    select(AgentRun).where(AgentRun.task_id == task_id, AgentRun.status == "active")
                )
                if run:
                    run.status = "interrupted"
                    run.finished_at = _now()
            session.commit()
        finally:
            session.close()
        for task_id in task_ids:
            session = self._session()
            try:
                task = session.get(AgentTask, task_id)
                if task and task.status in {
                    TaskState.QUEUED.value,
                    TaskState.WAITING_FOR_APPROVAL.value,
                    TaskState.WAITING_FOR_INPUT.value,
                }:
                    self.start(task_id)
            finally:
                session.close()

    def request_cancel(self, task_id: str) -> None:
        session = self._session()
        try:
            task = session.get(AgentTask, task_id)
            if task is None:
                raise TaskRuntimeError("task_not_found", "The task was not found.")
            state = TaskState(task.status)
            if state in {
                TaskState.COMPLETED,
                TaskState.FAILED,
                TaskState.CANCELED,
                TaskState.RECONCILIATION_REQUIRED,
            }:
                return
            if state != TaskState.CANCEL_REQUESTED:
                if TaskState.CANCEL_REQUESTED not in _ALLOWED_TRANSITIONS[state]:
                    raise TaskRuntimeError(
                        "invalid_transition", "This task cannot be canceled in its current state."
                    )
                task.status = TaskState.CANCEL_REQUESTED.value
                task.current_operation = "Cancellation requested; waiting for a safe checkpoint"
                task.updated_at = _now()
            session.commit()
        finally:
            session.close()
        self._write_event(task_id, "cancel_requested", "Cancellation requested.")
        self._signal(task_id)
        if task_id not in self._workers or self._workers[task_id].done():
            self._transition(task_id, TaskState.CANCELED, operation="Canceled")
            self._write_event(task_id, "canceled", "Task canceled before resuming.")

    def set_paused(self, task_id: str, paused: bool) -> None:
        target = TaskState.PAUSED if paused else TaskState.RUNNING
        self._transition(task_id, target, operation="Paused by user" if paused else "Resuming task")
        self._write_event(
            task_id, target.value, "Task paused by user." if paused else "Task resumed."
        )
        if not paused:
            self.start(task_id)

    def reconcile(self, task_id: str, resolution: str, evidence: str) -> None:
        """Require explicit user inspection before resolving an uncertain side effect."""
        if contains_credential_like_value(evidence):
            raise TaskRuntimeError(
                "unsafe_evidence", "Reconciliation evidence cannot contain credential-like content."
            )
        session = self._session()
        try:
            task = session.get(AgentTask, task_id)
            if task is None:
                raise TaskRuntimeError("task_not_found", "The task was not found.")
            if task.status != TaskState.RECONCILIATION_REQUIRED.value:
                raise TaskRuntimeError(
                    "task_not_reconciling", "This task does not require reconciliation."
                )
            step = session.scalar(
                select(TaskStep)
                .where(
                    TaskStep.task_id == task_id,
                    TaskStep.status == "reconciliation_required",
                )
                .order_by(TaskStep.ordinal)
                .limit(1)
            )
            if step is None:
                raise TaskRuntimeError(
                    "step_not_found", "The uncertain task operation was not found."
                )
            if resolution == "confirmed_completed":
                step.status = "succeeded"
                step.verified = True
                step.result_summary = "User verified operation effect: " + evidence[:180]
                checkpoint_state = "completed"
            elif resolution == "confirmed_not_completed":
                step.status = "pending"
                step.verified = False
                step.approval_id = None
                step.attempts = 0
                step.error_code = None
                step.error_message = None
                checkpoint_state = "failed"
            else:
                raise TaskRuntimeError(
                    "invalid_reconciliation", "The reconciliation decision is not supported."
                )
            step.updated_at = _now()
            checkpoint = session.scalar(
                select(TaskCheckpoint).where(
                    TaskCheckpoint.step_id == step.id,
                    TaskCheckpoint.state == "reconciliation_required",
                )
            )
            if checkpoint:
                checkpoint.state = checkpoint_state
                checkpoint.updated_at = _now()
            task.status = TaskState.QUEUED.value
            task.current_operation = "Continuing after user reconciliation"
            task.completed_at = None
            task.updated_at = _now()
            session.commit()
            step_id = step.id
        finally:
            session.close()
        self._write_event(
            task_id, "reconciled", "User reconciliation recorded: " + evidence[:350], step_id
        )
        self.start(task_id)

    def submit_input(self, task_id: str, response: str) -> None:
        session = self._session()
        try:
            task = session.get(AgentTask, task_id)
            if task is None:
                raise TaskRuntimeError("task_not_found", "The task was not found.")
            if task.status != TaskState.WAITING_FOR_INPUT.value:
                raise TaskRuntimeError(
                    "task_not_waiting", "This task is not waiting for user input."
                )
            task.input_response = response
            task.pending_question = None
            task.status = TaskState.PLANNING.value
            task.current_operation = "Incorporating your response"
            task.updated_at = _now()
            session.commit()
        finally:
            session.close()
        self._write_event(task_id, "input_received", "User input received; planning will continue.")
        self._signal(task_id)
        self.start(task_id)

    async def _run(self, task_id: str) -> None:
        provider: Any | None = None
        run_id: str | None = None
        self._signals.setdefault(task_id, asyncio.Event())
        try:
            session = self._session()
            try:
                task = session.get(AgentTask, task_id)
                if task is None or task.status in {
                    TaskState.COMPLETED.value,
                    TaskState.FAILED.value,
                    TaskState.CANCELED.value,
                    TaskState.RECONCILIATION_REQUIRED.value,
                    TaskState.PAUSED.value,
                }:
                    return
                if task.status == TaskState.CANCEL_REQUESTED.value:
                    self._transition(task_id, TaskState.CANCELED, operation="Canceled")
                    self._write_event(task_id, "canceled", "Task canceled.")
                    return
                model_id = task.model_id
                initial_state = task.status
            finally:
                session.close()
            if initial_state == TaskState.WAITING_FOR_INPUT.value:
                if not await self._await_user_input_or_cancel(task_id):
                    return
            has_plan = self._has_steps(task_id)
            if not has_plan or initial_state in {
                TaskState.PLANNING.value,
                TaskState.WAITING_FOR_INPUT.value,
            }:
                if self.provider_factory is not None:
                    # Test-only controlled providers keep the same adapter seam as earlier phases.
                    provider = self.provider_factory(
                        self.settings.openai_api_key.get_secret_value()
                        if self.settings.openai_api_key
                        else ""
                    )
                else:
                    provider = ProviderRegistry(self.database, self.settings).create(
                        model_id,
                        role="planning",
                        complexity_text=task.request_text,
                        scope=UsageScope(
                            scope_id=task_id,
                            operation="task_planning",
                            task_id=task_id,
                            conversation_id=task.conversation_id,
                        ),
                        require_tools=True,
                    )
            run = AgentRun(
                id=str(uuid4()),
                task_id=task_id,
                status="active",
                iteration_count=0,
                started_at=_now(),
                finished_at=None,
                last_error_code=None,
            )
            session = self._session()
            try:
                session.add(run)
                session.commit()
                run_id = run.id
            finally:
                session.close()

            plan_exists = self._has_steps(task_id)
            if not plan_exists:
                await self._plan(task_id, model_id, provider, run_id)
            if await self._handle_wait_or_cancel(task_id):
                return
            await self._execute_plan(task_id, model_id, provider, run_id)
        except asyncio.CancelledError:
            raise
        except TaskRuntimeError as exc:
            logger.info("agent task stopped (%s)", exc.code)
            self._fail_task(task_id, exc.code, exc.message, run_id)
        except ProviderFailure as exc:
            self._fail_task(task_id, exc.code, exc.message, run_id)
        except Exception as exc:
            logger.error("agent runtime failed (%s)", type(exc).__name__)
            self._fail_task(
                task_id,
                "agent_runtime_error",
                "The task could not be completed. Review its steps and retry safely.",
                run_id,
            )
        finally:
            if provider is not None:
                try:
                    await provider.close()
                except Exception:
                    logger.warning("agent provider close failed")
            self._finalize_run_for_task_state(task_id, run_id)
            self._signals.pop(task_id, None)

    def _has_steps(self, task_id: str) -> bool:
        session = self._session()
        try:
            return (
                session.scalar(select(TaskStep.id).where(TaskStep.task_id == task_id).limit(1))
                is not None
            )
        finally:
            session.close()

    async def _plan(self, task_id: str, model_id: str, provider: Any, run_id: str | None) -> None:
        for _attempt in range(MAX_PLANNING_ATTEMPTS):
            if await self._handle_wait_or_cancel(task_id):
                return
            self._transition(task_id, TaskState.PLANNING, operation="Planning bounded task steps")
            session = self._session()
            try:
                task = session.get(AgentTask, task_id)
                if task is None:
                    raise TaskRuntimeError("task_not_found", "The task was not found.")
                request_text = task.request_text
                prior_input = task.input_response
                task.input_response = None
                session.commit()
            finally:
                session.close()
            registry = self.registry_factory(self.settings)
            descriptions = [
                {
                    "name": item.name,
                    "description": item.description,
                    "risk": item.risk,
                    "parameters": item.input_model.model_json_schema(),
                    "requires_approval": item.risk != "read_only",
                }
                for item in registry.discover()
            ]
            developer = (
                "You are the bounded JARVIS task planner. Create at most 12 ordered steps using "
                "only the listed registry tools. Do not claim execution. Include dependencies for "
                "required ordering. Ask one concise question in question and return no steps if a "
                "consequential action or required scope is ambiguous. Never invent tool names, "
                "permissions, results, or user approval. The application will validate "
                "every step.\n"
                f"Available tools: {json.dumps(descriptions, ensure_ascii=False)}"
            )
            content = f"Task: {request_text}"
            if prior_input:
                content += f"\nUser clarification: {prior_input}"
            schema = AgentPlan.model_json_schema()
            response = await provider.complete_with_tools(
                [
                    {"role": "developer", "content": developer},
                    {"role": "user", "content": content},
                ],
                model_id,
                [
                    {
                        "type": "function",
                        "name": "submit_agent_plan",
                        "description": (
                            "Return a bounded task plan or ask the user one clarification question."
                        ),
                        "parameters": schema,
                        "strict": True,
                    }
                ],
            )
            self._increment_run(run_id, 1)
            plan_call = next(
                (call for call in response.calls if call.name == "submit_agent_plan"), None
            )
            if plan_call is None:
                raise TaskRuntimeError(
                    "invalid_plan", "The planner did not return a validated task plan."
                )
            try:
                plan = AgentPlan.model_validate_json(plan_call.arguments)
            except ValidationError:
                raise TaskRuntimeError(
                    "invalid_plan", "The generated plan did not match the required task schema."
                ) from None
            if plan.question:
                if plan.steps:
                    raise TaskRuntimeError(
                        "invalid_plan", "A clarification plan cannot include executable steps."
                    )
                if contains_credential_like_value(plan.question):
                    raise TaskRuntimeError(
                        "unsafe_plan", "The clarification question was withheld as unsafe."
                    )
                self._wait_for_input(task_id, plan.question)
                if not await self._await_user_input_or_cancel(task_id):
                    return
                continue
            self._persist_plan(task_id, plan, registry)
            self._write_event(
                task_id, "plan_ready", f"Plan prepared with {len(plan.steps)} bounded step(s)."
            )
            return
        raise TaskRuntimeError(
            "planning_limit", "The task needs more clarification than the allowed planning limit."
        )

    def _persist_plan(self, task_id: str, plan: AgentPlan, registry: ToolRegistry) -> None:
        if not plan.steps:
            raise TaskRuntimeError("empty_plan", "The planner returned no actionable steps.")
        keys = [step.key for step in plan.steps]
        if len(keys) != len(set(keys)):
            raise TaskRuntimeError("invalid_plan", "The plan contains duplicate step identifiers.")
        ordered_steps = self._topological_order(plan)
        key_to_step: dict[str, TaskStep] = {}
        session = self._session()
        try:
            if session.scalar(select(TaskStep.id).where(TaskStep.task_id == task_id).limit(1)):
                return
            for ordinal, spec in enumerate(ordered_steps):
                if any(
                    contains_credential_like_value(value)
                    for value in (spec.title, spec.description)
                ):
                    raise TaskRuntimeError("unsafe_plan", "A planned step was withheld as unsafe.")
                try:
                    arguments = json.loads(spec.arguments_json)
                except json.JSONDecodeError:
                    raise TaskRuntimeError(
                        "invalid_plan", "A planned operation did not contain valid JSON arguments."
                    ) from None
                if not isinstance(arguments, dict):
                    raise TaskRuntimeError(
                        "invalid_plan", "Planned operation arguments must be a JSON object."
                    )
                try:
                    prepared = registry.prepare(spec.tool_name, arguments)
                except ToolRequestError as exc:
                    raise TaskRuntimeError(exc.code, exc.message) from None
                db_step = TaskStep(
                    id=str(uuid4()),
                    task_id=task_id,
                    ordinal=ordinal,
                    title=spec.title,
                    description=spec.description,
                    tool_name=spec.tool_name,
                    arguments_json=prepared.arguments_json,
                    status="pending",
                    attempts=0,
                    action_hash=prepared.action_hash,
                    approval_id=None,
                    result_summary=None,
                    error_code=None,
                    error_message=None,
                    verified=False,
                    created_at=_now(),
                    updated_at=_now(),
                )
                session.add(db_step)
                key_to_step[spec.key] = db_step
            session.flush()
            for spec in ordered_steps:
                if len(spec.depends_on) != len(set(spec.depends_on)):
                    raise TaskRuntimeError("invalid_plan", "A step repeats a dependency.")
                for key in spec.depends_on:
                    if key not in key_to_step:
                        raise TaskRuntimeError("invalid_plan", "A step depends on an unknown step.")
                    if key == spec.key:
                        raise TaskRuntimeError(
                            "invalid_plan", "A task step cannot depend on itself."
                        )
                    session.add(
                        TaskStepDependency(
                            step_id=key_to_step[spec.key].id,
                            depends_on_step_id=key_to_step[key].id,
                        )
                    )
            self._assert_acyclic(plan)
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    @staticmethod
    def _assert_acyclic(plan: AgentPlan) -> None:
        by_key = {step.key: step for step in plan.steps}
        for step in plan.steps:
            if len(step.depends_on) != len(set(step.depends_on)):
                raise TaskRuntimeError("invalid_plan", "A step repeats a dependency.")
            if any(dependency not in by_key for dependency in step.depends_on):
                raise TaskRuntimeError("invalid_plan", "A step depends on an unknown step.")
        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(key: str) -> None:
            if key in visiting:
                raise TaskRuntimeError("invalid_plan", "The plan contains a dependency cycle.")
            if key in visited:
                return
            visiting.add(key)
            for dependency in by_key[key].depends_on:
                visit(dependency)
            visiting.remove(key)
            visited.add(key)

        for key in by_key:
            visit(key)

    @classmethod
    def _topological_order(cls, plan: AgentPlan) -> list[PlannedStep]:
        cls._assert_acyclic(plan)
        ordered: list[PlannedStep] = []
        completed: set[str] = set()
        while len(ordered) < len(plan.steps):
            ready = [
                step
                for step in plan.steps
                if step.key not in completed and set(step.depends_on) <= completed
            ]
            if not ready:
                raise TaskRuntimeError("invalid_plan", "The plan contains unresolved dependencies.")
            for step in ready:
                ordered.append(step)
                completed.add(step.key)
        return ordered

    def _wait_for_input(self, task_id: str, question: str) -> None:
        session = self._session()
        try:
            task = session.get(AgentTask, task_id)
            if not task:
                raise TaskRuntimeError("task_not_found", "The task was not found.")
            task.pending_question = question
            task.status = TaskState.WAITING_FOR_INPUT.value
            task.current_operation = question[:240]
            task.updated_at = _now()
            session.commit()
        finally:
            session.close()
        self._write_event(task_id, "waiting_for_input", question)

    async def _await_user_input_or_cancel(self, task_id: str) -> bool:
        while True:
            state = self._get_state(task_id)
            if state == TaskState.PLANNING.value:
                return True
            if state == TaskState.CANCEL_REQUESTED.value:
                self._transition(task_id, TaskState.CANCELED, operation="Canceled")
                self._write_event(task_id, "canceled", "Task canceled while waiting for input.")
                return False
            await asyncio.sleep(0.25)

    async def _execute_plan(
        self, task_id: str, model_id: str, provider: Any, run_id: str | None
    ) -> None:
        del model_id, provider
        current_state = self._get_state(task_id)
        if current_state in {TaskState.QUEUED.value, TaskState.PLANNING.value}:
            self._transition(
                task_id, TaskState.RUNNING, operation="Executing the approved registry-backed plan"
            )
        registry = self.registry_factory(self.settings)
        project_rows = ProjectService(self.settings).list_projects()
        catalog = ProjectCatalog(
            tuple({key: str(value) for key, value in project.items()} for project in project_rows)
        )
        context = ToolContext(tuple(self.settings.approved_workspaces), catalog)
        session = self._session()
        try:
            steps = list(
                session.scalars(
                    select(TaskStep).where(TaskStep.task_id == task_id).order_by(TaskStep.ordinal)
                )
            )
            dependencies = {
                row.id: set(
                    session.scalars(
                        select(TaskStepDependency.depends_on_step_id).where(
                            TaskStepDependency.step_id == row.id
                        )
                    )
                )
                for row in steps
            }
        finally:
            session.close()
        if not steps or len(steps) > MAX_PLAN_STEPS:
            raise TaskRuntimeError("invalid_plan", "The task has no valid bounded plan.")

        for step_snapshot in steps:
            if await self._handle_wait_or_cancel(task_id):
                return
            if step_snapshot.status == "succeeded":
                continue
            if step_snapshot.status == "reconciliation_required":
                self._transition(
                    task_id,
                    TaskState.RECONCILIATION_REQUIRED,
                    operation="Reconcile an interrupted operation",
                )
                return
            if step_snapshot.status == "failed":
                self._transition(
                    task_id, TaskState.FAILED, operation="Task stopped after a failed step"
                )
                self._finish_run(run_id, "failed", step_snapshot.error_code)
                return
            session = self._session()
            try:
                verified_ids = set(
                    session.scalars(
                        select(TaskStep.id).where(
                            TaskStep.task_id == task_id,
                            TaskStep.status == "succeeded",
                            TaskStep.verified.is_(True),
                        )
                    )
                )
            finally:
                session.close()
            if not dependencies[step_snapshot.id] <= verified_ids:
                raise TaskRuntimeError(
                    "dependency_not_satisfied", "A task step dependency was not verified."
                )
            if self._iteration_count(run_id) >= MAX_RUN_ITERATIONS:
                raise TaskRuntimeError(
                    "iteration_limit", "The task reached its maximum execution-step limit."
                )
            await self._execute_step(task_id, step_snapshot.id, registry, context)
            self._increment_run(run_id, 1)
            state = self._get_state(task_id)
            if state in {
                TaskState.WAITING_FOR_APPROVAL.value,
                TaskState.PAUSED.value,
                TaskState.WAITING_FOR_INPUT.value,
                TaskState.CANCEL_REQUESTED.value,
                TaskState.RECONCILIATION_REQUIRED.value,
            }:
                if state == TaskState.WAITING_FOR_APPROVAL.value:
                    await self._wait_until_not(
                        task_id, {TaskState.WAITING_FOR_APPROVAL.value, TaskState.PAUSED.value}
                    )
                    if self._get_state(task_id) == TaskState.CANCEL_REQUESTED.value:
                        await self._handle_wait_or_cancel(task_id)
                        return
                    await self._execute_step(task_id, step_snapshot.id, registry, context)
                elif state == TaskState.PAUSED.value:
                    await self._wait_until_not(task_id, {TaskState.PAUSED.value})
                    if await self._handle_wait_or_cancel(task_id):
                        return
                    await self._execute_step(task_id, step_snapshot.id, registry, context)
                elif state == TaskState.WAITING_FOR_INPUT.value:
                    return
                else:
                    return
            refreshed = self._step(step_snapshot.id)
            if refreshed.status == "pending":
                await self._execute_step(task_id, step_snapshot.id, registry, context)
                refreshed = self._step(step_snapshot.id)
            if refreshed.status != "succeeded":
                self._transition(
                    task_id, TaskState.FAILED, operation="Task stopped after an unsuccessful step"
                )
                self._finish_run(run_id, "failed", refreshed.error_code)
                return

        self._transition(task_id, TaskState.VERIFYING, operation="Verifying completed steps")
        session = self._session()
        try:
            final_steps = list(
                session.scalars(
                    select(TaskStep).where(TaskStep.task_id == task_id).order_by(TaskStep.ordinal)
                )
            )
            valid = bool(final_steps) and all(
                item.status == "succeeded" and item.verified for item in final_steps
            )
            if valid:
                summaries = [
                    item.result_summary or f"{item.title} completed" for item in final_steps
                ]
                task = session.get(AgentTask, task_id)
                assert task is not None
                task.result_summary = "Verified completed steps: " + "; ".join(summaries)
                task.current_operation = "All planned steps verified"
                task.status = TaskState.COMPLETED.value
                task.completed_at = _now()
                task.updated_at = _now()
                session.commit()
            else:
                task = session.get(AgentTask, task_id)
                if task:
                    task.status = TaskState.FAILED.value
                    task.current_operation = "Final verification failed"
                    task.completed_at = _now()
                    session.commit()
        finally:
            session.close()
        if valid:
            self._write_event(
                task_id,
                "completed",
                "All planned tool steps completed and passed result verification.",
            )
            self._finish_run(run_id, "completed", None)
        else:
            self._write_event(
                task_id,
                "verification_failed",
                "Final verification failed; no success summary was recorded.",
            )
            self._finish_run(run_id, "failed", "verification_failed")

    async def _execute_step(
        self, task_id: str, step_id: str, registry: ToolRegistry, context: ToolContext
    ) -> None:
        step = self._step(step_id)
        if step.status == "succeeded":
            return
        try:
            args = json.loads(step.arguments_json)
            prepared = registry.prepare(step.tool_name, args)
        except (json.JSONDecodeError, ToolRequestError):
            self._step_failed(
                step_id,
                "invalid_tool_request",
                "The saved operation no longer matches an enabled registry tool.",
            )
            return
        if step.action_hash != prepared.action_hash:
            self._step_failed(
                step_id,
                "action_changed",
                "The validated operation changed; a new plan is required.",
            )
            return
        occurrences = self._count_action_hash(
            task_id, prepared.action_hash, exclude_step_id=step_id
        )
        if occurrences > 0:
            if prepared.definition.risk != "read_only":
                self._mark_reconciliation(
                    task_id,
                    step_id,
                    "repeated_action",
                    "A repeated consequential action was stopped for reconciliation.",
                )
            else:
                self._step_failed(
                    step_id,
                    "repeated_action",
                    "A repeated operation was stopped to prevent duplicate work.",
                )
            return

        decision = registry.permission_engine.authorize(prepared, context)
        if not decision.allowed:
            self._step_failed(step_id, "permission_denied", decision.message)
            return
        grant: ApprovalGrant | None = None
        if decision.requires_approval:
            approval_id = step.approval_id
            if not approval_id:
                approval_session = self._session()
                try:
                    approval_summary = prepared.definition.summarize(prepared.parsed_input, context)
                    if contains_credential_like_value(approval_summary):
                        approval_summary = (
                            "A limited operation was requested in an approved workspace."
                        )
                    approval = ApprovalService(
                        approval_session, ttl_seconds=self.settings.tool_approval_ttl_seconds
                    ).request(
                        prepared,
                        approval_summary,
                        task_id=task_id,
                        task_step_id=step_id,
                    )
                    approval_id = approval.id
                finally:
                    approval_session.close()
                session = self._session()
                try:
                    record = session.get(TaskStep, step_id)
                    assert record is not None
                    record.approval_id = approval_id
                    record.status = "waiting_for_approval"
                    record.updated_at = _now()
                    session.commit()
                finally:
                    session.close()
                self._transition(
                    task_id,
                    TaskState.WAITING_FOR_APPROVAL,
                    operation="Waiting for approval: " + step.title,
                )
                self._write_event(
                    task_id, "waiting_for_approval", "Approval required for: " + step.title, step_id
                )
            status_value = self._approval_status(approval_id)
            if status_value == "pending":
                return
            if status_value == "approved":
                consume_session = self._session()
                try:
                    grant = ApprovalService(
                        consume_session, ttl_seconds=self.settings.tool_approval_ttl_seconds
                    ).consume(prepared, approval_id)
                finally:
                    consume_session.close()
                if grant is None:
                    self._mark_reconciliation(
                        task_id,
                        step_id,
                        "approval_consumed_without_dispatch",
                        "Approval was consumed but execution status is uncertain; "
                        "reconcile before retrying.",
                    )
                    return
            else:
                self._step_failed(
                    step_id,
                    f"approval_{status_value}",
                    "The action was not approved or the approval expired.",
                )
                return
        self._mark_dispatch_intent(task_id, step_id, prepared.action_hash)
        outcome = await registry.dispatch(prepared, context, approval=grant)
        audit_session = self._session()
        try:
            record_tool_outcome(audit_session, prepared, outcome)
        finally:
            audit_session.close()
        if outcome.status == "completed":
            summary = prepared.definition.summarize(prepared.parsed_input, context)
            if contains_credential_like_value(summary):
                summary = f"{step.title} completed in an approved scope."
            session = self._session()
            try:
                record = session.get(TaskStep, step_id)
                assert record is not None
                record.status = "succeeded"
                record.result_summary = summary[:240]
                record.error_code = None
                record.error_message = None
                record.verified = outcome.output is not None
                record.updated_at = _now()
                checkpoint = session.scalar(
                    select(TaskCheckpoint).where(
                        TaskCheckpoint.step_id == step_id, TaskCheckpoint.state == "intent"
                    )
                )
                if checkpoint:
                    checkpoint.state = "completed"
                    checkpoint.updated_at = _now()
                task = session.get(AgentTask, task_id)
                if task:
                    if task.status not in {
                        TaskState.PAUSED.value,
                        TaskState.CANCEL_REQUESTED.value,
                    }:
                        task.status = TaskState.RUNNING.value
                    task.current_operation = "Completed: " + step.title
                    task.updated_at = _now()
                session.commit()
            finally:
                session.close()
            self._write_event(task_id, "step_completed", summary, step_id)
        else:
            if prepared.definition.risk != "read_only":
                self._mark_reconciliation(
                    task_id,
                    step_id,
                    outcome.code or "ambiguous_tool_failure",
                    "The operation may have had an effect; verify it before any retry.",
                )
            else:
                current = self._step(step_id)
                if current.attempts < MAX_STEP_ATTEMPTS:
                    session = self._session()
                    try:
                        record = session.get(TaskStep, step_id)
                        if record:
                            record.status = "pending"
                            record.error_code = outcome.code or "tool_failed"
                            record.error_message = _safe_event_message(
                                outcome.message or "The tool operation failed."
                            )
                            record.updated_at = _now()
                            checkpoint = session.scalar(
                                select(TaskCheckpoint).where(
                                    TaskCheckpoint.step_id == step_id,
                                    TaskCheckpoint.state == "intent",
                                )
                            )
                            if checkpoint:
                                checkpoint.state = "failed"
                                checkpoint.updated_at = _now()
                            session.commit()
                    finally:
                        session.close()
                    self._write_event(
                        task_id,
                        "step_retry",
                        "A read-only step failed and will be retried within the configured limit.",
                        step_id,
                    )
                else:
                    self._step_failed(
                        step_id,
                        outcome.code or "tool_failed",
                        outcome.message or "The tool operation failed.",
                    )

    def _mark_dispatch_intent(self, task_id: str, step_id: str, action_hash: str) -> None:
        session = self._session()
        try:
            step = session.get(TaskStep, step_id)
            if not step:
                raise TaskRuntimeError("step_not_found", "The task step was not found.")
            step.status = "running"
            step.attempts += 1
            step.action_hash = action_hash
            step.updated_at = _now()
            session.add(
                TaskCheckpoint(
                    id=str(uuid4()),
                    task_id=task_id,
                    step_id=step_id,
                    action_hash=action_hash,
                    state="intent",
                    created_at=_now(),
                    updated_at=_now(),
                )
            )
            task = session.get(AgentTask, task_id)
            if task:
                task.status = TaskState.RUNNING.value
                task.current_operation = step.title
                task.updated_at = _now()
            session.commit()
        finally:
            session.close()
        self._write_event(task_id, "step_started", "Started: " + self._step(step_id).title, step_id)

    def _mark_reconciliation(self, task_id: str, step_id: str, code: str, message: str) -> None:
        session = self._session()
        try:
            step = session.get(TaskStep, step_id)
            if step:
                step.status = "reconciliation_required"
                step.error_code = code[:64]
                step.error_message = _safe_event_message(message)
                step.updated_at = _now()
            checkpoint = session.scalar(
                select(TaskCheckpoint).where(
                    TaskCheckpoint.step_id == step_id, TaskCheckpoint.state == "intent"
                )
            )
            if checkpoint:
                checkpoint.state = "reconciliation_required"
                checkpoint.updated_at = _now()
            task = session.get(AgentTask, task_id)
            if task:
                task.status = TaskState.RECONCILIATION_REQUIRED.value
                task.current_operation = "Reconciliation required: " + (
                    step.title if step else "operation"
                )
                task.completed_at = _now()
                task.updated_at = _now()
            session.commit()
        finally:
            session.close()
        self._write_event(task_id, "reconciliation_required", message, step_id)

    def _step_failed(self, step_id: str, code: str, message: str) -> None:
        session = self._session()
        try:
            step = session.get(TaskStep, step_id)
            if step:
                step.status = "failed"
                step.error_code = code[:64]
                step.error_message = _safe_event_message(message)
                step.updated_at = _now()
                checkpoint = session.scalar(
                    select(TaskCheckpoint).where(
                        TaskCheckpoint.step_id == step_id, TaskCheckpoint.state == "intent"
                    )
                )
                if checkpoint:
                    checkpoint.state = "failed"
                    checkpoint.updated_at = _now()
                task_id = step.task_id
                session.commit()
            else:
                return
        finally:
            session.close()
        self._write_event(task_id, "step_failed", message, step_id)

    def _fail_task(self, task_id: str, code: str, message: str, run_id: str | None) -> None:
        session = self._session()
        try:
            task = session.get(AgentTask, task_id)
            if task and task.status not in {
                TaskState.CANCELED.value,
                TaskState.COMPLETED.value,
                TaskState.RECONCILIATION_REQUIRED.value,
            }:
                if task.status == TaskState.CANCEL_REQUESTED.value:
                    task.status = TaskState.CANCELED.value
                    task.current_operation = "Canceled"
                else:
                    task.status = TaskState.FAILED.value
                    task.current_operation = "Task failed"
                    task.result_summary = None
                task.pending_question = None
                task.completed_at = _now()
                task.updated_at = _now()
                session.commit()
        finally:
            session.close()
        self._write_event(task_id, "failed", message)
        self._finish_run(run_id, "failed", code)

    async def _handle_wait_or_cancel(self, task_id: str) -> bool:
        state = self._get_state(task_id)
        if state == TaskState.CANCEL_REQUESTED.value:
            self._transition(task_id, TaskState.CANCELED, operation="Canceled")
            self._write_event(task_id, "canceled", "Task canceled at a safe checkpoint.")
            return True
        if state == TaskState.PAUSED.value:
            await self._wait_until_not(task_id, {TaskState.PAUSED.value})
            return await self._handle_wait_or_cancel(task_id)
        return False

    async def _wait_until_not(self, task_id: str, states: set[str]) -> None:
        while self._get_state(task_id) in states:
            signal = self._signals.setdefault(task_id, asyncio.Event())
            signal.clear()
            try:
                await asyncio.wait_for(signal.wait(), timeout=0.25)
            except TimeoutError:
                pass

    def _get_state(self, task_id: str) -> str:
        session = self._session()
        try:
            task = session.get(AgentTask, task_id)
            return task.status if task else TaskState.FAILED.value
        finally:
            session.close()

    def _approval_status(self, approval_id: str) -> str:
        session = self._session()
        try:
            approval = session.get(ToolApproval, approval_id)
            if approval is None:
                return "expired"
            if approval.status == "pending" and approval.expires_at <= _now():
                approval.status = "expired"
                session.commit()
                return "expired"
            return approval.status
        finally:
            session.close()

    def _step(self, step_id: str) -> TaskStep:
        session = self._session()
        try:
            step = session.get(TaskStep, step_id)
            if step is None:
                raise TaskRuntimeError("step_not_found", "The task step was not found.")
            session.expunge(step)
            return step
        finally:
            session.close()

    def _count_action_hash(self, task_id: str, action_hash: str, *, exclude_step_id: str) -> int:
        session = self._session()
        try:
            return len(
                list(
                    session.scalars(
                        select(TaskStep.id).where(
                            TaskStep.task_id == task_id,
                            TaskStep.action_hash == action_hash,
                            TaskStep.id != exclude_step_id,
                            TaskStep.status != "pending",
                        )
                    )
                )
            )
        finally:
            session.close()

    def _increment_run(self, run_id: str | None, amount: int) -> None:
        if not run_id:
            return
        session = self._session()
        try:
            run = session.get(AgentRun, run_id)
            if run:
                run.iteration_count += amount
                if run.iteration_count > MAX_RUN_ITERATIONS:
                    raise TaskRuntimeError(
                        "iteration_limit", "The task exceeded its bounded execution limit."
                    )
                session.commit()
        finally:
            session.close()

    def _iteration_count(self, run_id: str | None) -> int:
        if not run_id:
            return 0
        session = self._session()
        try:
            run = session.get(AgentRun, run_id)
            return run.iteration_count if run else 0
        finally:
            session.close()

    def _finalize_run_for_task_state(self, task_id: str, run_id: str | None) -> None:
        if not run_id:
            return
        state = self._get_state(task_id)
        mapping = {
            TaskState.COMPLETED.value: "completed",
            TaskState.FAILED.value: "failed",
            TaskState.CANCELED.value: "canceled",
            TaskState.RECONCILIATION_REQUIRED.value: "interrupted",
        }
        if state in mapping:
            self._finish_run(run_id, mapping[state], None)

    def _finish_run(self, run_id: str | None, status: str, code: str | None) -> None:
        if not run_id:
            return
        session = self._session()
        try:
            run = session.get(AgentRun, run_id)
            if run and run.status == "active":
                run.status = status
                run.finished_at = _now()
                run.last_error_code = code
                session.commit()
        finally:
            session.close()
