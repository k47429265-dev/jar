"""Local project workspace API; project identifiers never expose filesystem paths."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.projects import ProjectError, ProjectService

router = APIRouter(prefix="/api/v1/projects", tags=["projects"])


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)


class ProjectFileWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(max_length=10_485_760)


class ProjectSnapshotCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(default="", max_length=100)


class ProjectCompare(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(max_length=10_485_760)


def _service(request: Request) -> ProjectService:
    try:
        return ProjectService(request.app.state.settings)
    except ProjectError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail={"code": error.code, "message": error.message},
        ) from None


def _call(operation):
    try:
        return operation()
    except ProjectError as error:
        raise HTTPException(
            status_code=error.status_code, detail={"code": error.code, "message": error.message}
        ) from None


@router.get("")
def list_projects(request: Request) -> dict[str, object]:
    return {"items": _service(request).list_projects()}


@router.post("", status_code=201)
def create_project(payload: ProjectCreate, request: Request) -> dict[str, object]:
    return _call(lambda: _service(request).create(payload.name, payload.description))


@router.post("/import", status_code=201)
async def import_project(
    request: Request,
    name: Annotated[str, Query(min_length=1, max_length=100)],
    description: Annotated[str, Query(max_length=1000)] = "",
) -> dict[str, object]:
    service = _service(request)
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > service.max_archive_bytes:
            raise HTTPException(
                status_code=413,
                detail={
                    "code": "archive_too_large",
                    "message": "The uploaded archive exceeds the configured limit.",
                },
            )
        chunks.append(chunk)
    return _call(lambda: service.import_zip(name, description, b"".join(chunks)))


@router.get("/{project_id}")
def get_project(project_id: str, request: Request) -> dict[str, object]:
    return _call(lambda: _service(request).get(project_id))


@router.get("/{project_id}/tree")
def project_tree(project_id: str, request: Request) -> dict[str, object]:
    return _call(lambda: _service(request).tree(project_id))


@router.get("/{project_id}/files")
def read_file(
    project_id: str, request: Request, path: Annotated[str, Query(min_length=1, max_length=512)]
) -> dict[str, object]:
    return _call(lambda: _service(request).read_file(project_id, path))


@router.put("/{project_id}/files")
def write_file(
    project_id: str,
    payload: ProjectFileWrite,
    request: Request,
    path: Annotated[str, Query(min_length=1, max_length=512)],
) -> dict[str, object]:
    return _call(lambda: _service(request).write_file(project_id, path, payload.content))


@router.get("/{project_id}/search")
def search_files(
    project_id: str,
    request: Request,
    q: Annotated[str, Query(min_length=1, max_length=120)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, object]:
    return _call(lambda: {"items": _service(request).search(project_id, q, limit)})


@router.post("/{project_id}/compare")
def compare_file(
    project_id: str,
    payload: ProjectCompare,
    request: Request,
    path: Annotated[str, Query(min_length=1, max_length=512)],
) -> dict[str, object]:
    return _call(lambda: _service(request).compare(project_id, path, payload.content))


@router.get("/{project_id}/snapshots")
def list_snapshots(project_id: str, request: Request) -> dict[str, object]:
    return _call(lambda: {"items": _service(request).list_snapshots(project_id)})


@router.post("/{project_id}/snapshots", status_code=201)
def create_snapshot(
    project_id: str, payload: ProjectSnapshotCreate, request: Request
) -> dict[str, object]:
    return _call(lambda: _service(request).create_snapshot(project_id, payload.label))


@router.post("/{project_id}/snapshots/{snapshot_id}/restore")
def restore_snapshot(project_id: str, snapshot_id: str, request: Request) -> dict[str, object]:
    return _call(lambda: _service(request).restore_snapshot(project_id, snapshot_id))


@router.get("/{project_id}/export")
def export_project(project_id: str, request: Request) -> Response:
    data = _call(lambda: _service(request).export_zip(project_id))
    return Response(
        data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="project-{project_id}.zip"'},
    )
