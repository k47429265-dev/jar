"""Local project workspace API; project identifiers never expose filesystem paths."""

from __future__ import annotations

from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.chat import ProviderFailure
from app.costs import UsageScope
from app.project_development import DevelopmentError, generate_project_proposal
from app.projects import ProjectError, ProjectService
from app.provider_runtime import ProviderRegistry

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


class ProjectInstructions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    instructions: str = Field(max_length=4000)


class ProjectCompare(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(max_length=10_485_760)


class DevelopmentProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requirement: str = Field(min_length=1, max_length=12_000)
    model_id: str = Field(default="auto", min_length=1, max_length=180)
    context_paths: list[Annotated[str, Field(min_length=1, max_length=512)]] = Field(
        default_factory=list, max_length=24
    )
    project_instructions: str | None = Field(default=None, max_length=4000)


class GeneratedFileChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, max_length=512)
    content: str = Field(max_length=10_485_760)
    base_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    base_content: str | None = Field(default=None, max_length=262144)
    purpose: str | None = Field(default=None, max_length=500)
    action: str | None = Field(default=None, pattern=r"^(create|update)$")


class ApplyGeneratedFiles(BaseModel):
    model_config = ConfigDict(extra="forbid")
    files: list[GeneratedFileChange] = Field(min_length=1, max_length=20)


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


@router.put("/{project_id}/instructions")
def set_project_instructions(
    project_id: str, payload: ProjectInstructions, request: Request
) -> dict[str, object]:
    return _call(lambda: _service(request).set_instructions(project_id, payload.instructions))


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


@router.post("/{project_id}/development/propose")
async def propose_project_changes(
    project_id: str, payload: DevelopmentProposalRequest, request: Request
) -> dict[str, object]:
    """Analyze requirements and return a validated proposal without writing or executing it."""
    service = _service(request)
    tree = _call(lambda: service.tree(project_id))

    def collect(entries: list[dict[str, object]]) -> dict[str, int]:
        files: dict[str, int] = {}
        for entry in entries:
            if entry.get("type") == "file" and isinstance(entry.get("path"), str):
                files[str(entry["path"])] = int(entry.get("size_bytes", 0))
            elif entry.get("type") == "directory" and isinstance(entry.get("children"), list):
                files.update(collect(entry["children"]))
        return files

    file_sizes = collect(tree["entries"])
    occupied = set(file_sizes) | {"project_summary.md"}
    if len(set(payload.context_paths)) != len(payload.context_paths):
        raise HTTPException(status_code=422, detail="Project context paths must be unique.")
    if any(path not in file_sizes for path in payload.context_paths):
        raise HTTPException(
            status_code=404, detail="A selected project context file was not found."
        )
    if any(file_sizes[path] > 12_000 for path in payload.context_paths):
        raise HTTPException(
            status_code=413,
            detail="Selected context files must be no larger than 12,000 bytes each.",
        )
    if sum(file_sizes[path] for path in payload.context_paths) > 48_000:
        raise HTTPException(
            status_code=413,
            detail="Selected project context exceeds the 48,000-byte total limit.",
        )
    context: dict[str, str] = {}
    for path in payload.context_paths:
        context[path] = _call(lambda path=path: service.read_file(project_id, path))["content"]

    settings = request.app.state.settings
    scope = UsageScope(
        scope_id=f"project:{project_id}:{uuid4()}",
        operation="project_generation",
    )
    try:
        provider = ProviderRegistry(request.app.state.database, settings).create(
            payload.model_id,
            role="complex",
            complexity_text=payload.requirement,
            scope=scope,
            require_tools=True,
        )
    except ProviderFailure as error:
        raise HTTPException(
            status_code=503, detail={"code": error.code, "message": error.message}
        ) from None
    try:
        return await generate_project_proposal(
            provider,
            payload.requirement,
            existing_files=context,
            project_instructions=(
                payload.project_instructions
                if payload.project_instructions is not None
                else service.get(project_id).get("instructions", "")
            ),
            occupied_paths=occupied,
            max_file_bytes=service.max_file_bytes,
        )
    except DevelopmentError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail={"code": error.code, "message": error.message},
        ) from None
    except ProviderFailure as error:
        raise HTTPException(
            status_code=502, detail={"code": error.code, "message": error.message}
        ) from None
    finally:
        await provider.close()


@router.post("/{project_id}/development/apply")
def apply_project_changes(
    project_id: str, payload: ApplyGeneratedFiles, request: Request
) -> dict[str, object]:
    """Apply an explicit user-approved proposal only if its base files are unchanged."""
    changes = [change.model_dump() for change in payload.files]
    applied = _call(lambda: _service(request).apply_generated_files(project_id, changes))
    return {
        "items": applied,
        "execution_status": "not_executed",
        "verification_status": "not_verified",
    }


@router.get("/{project_id}/export")
def export_project(project_id: str, request: Request) -> Response:
    data = _call(lambda: _service(request).export_zip(project_id))
    return Response(
        data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="project-{project_id}.zip"'},
    )
