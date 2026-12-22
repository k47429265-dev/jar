"""API for bounded, explicitly approved cloud project execution."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict

from app.project_execution import ExecutionError, ExecutionService
from app.projects import ProjectError, ProjectService

router = APIRouter(prefix="/api/v1/projects", tags=["project-execution"])


class ExecutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    runtime: Literal["python", "node"]
    operation: Literal["build", "test", "preview"]
    approved: bool


def _error(error: ExecutionError | ProjectError) -> HTTPException:
    code = error.code
    message = error.message
    status = error.status_code
    return HTTPException(status_code=status, detail={"code": code, "message": message})


def _service(request: Request) -> ExecutionService:
    service = request.app.state.project_execution_service
    if not isinstance(service, ExecutionService):
        raise HTTPException(
            status_code=503,
            detail={"code": "execution_unavailable", "message": "Cloud execution is unavailable."},
        )
    return service


@router.post("/{project_id}/executions", status_code=202)
async def start_execution(
    project_id: str, payload: ExecutionRequest, request: Request
) -> dict[str, object]:
    """Start an approved fixed-plan execution and return immediately."""
    if not payload.approved:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "approval_required",
                "message": "Explicit user approval is required before project execution.",
            },
        )
    try:
        ProjectService(request.app.state.settings).get(project_id)
        record = await _service(request).create(project_id, payload.runtime, payload.operation)
    except (ExecutionError, ProjectError) as error:
        raise _error(error) from None
    return record.public()


@router.get("/{project_id}/executions/{execution_id}")
async def get_execution(project_id: str, execution_id: str, request: Request) -> dict[str, object]:
    try:
        record = await _service(request).get(execution_id)
    except ExecutionError as error:
        raise _error(error) from None
    if record.project_id != project_id:
        raise HTTPException(
            status_code=404,
            detail={"code": "execution_not_found", "message": "The execution was not found."},
        )
    return record.public()


@router.post("/{project_id}/executions/{execution_id}/cancel")
async def cancel_execution(
    project_id: str, execution_id: str, request: Request
) -> dict[str, object]:
    service = _service(request)
    try:
        existing = await service.get(execution_id)
        if existing.project_id != project_id:
            raise ExecutionError("execution_not_found", "The execution was not found.", 404)
        record = await service.cancel(execution_id)
    except ExecutionError as error:
        raise _error(error) from None
    return record.public()


@router.get("/{project_id}/executions/{execution_id}/artifacts")
async def download_artifact(project_id: str, execution_id: str, request: Request) -> Response:
    try:
        service = _service(request)
        record = await service.get(execution_id)
        if record.project_id != project_id:
            raise ExecutionError("execution_not_found", "The execution was not found.", 404)
        data = await service.artifact(execution_id)
    except ExecutionError as error:
        raise _error(error) from None
    return Response(
        data,
        media_type="application/gzip",
        headers={
            "Content-Disposition": (
                f'attachment; filename="execution-{execution_id}-artifacts.tar.gz"'
            )
        },
    )
