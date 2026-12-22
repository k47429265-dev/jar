"""Local project workspace API; project identifiers never expose filesystem paths."""

from __future__ import annotations

import hashlib
import json
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.chat import ProviderFailure
from app.costs import UsageScope
from app.project_debugging import (
    DebuggingError,
    classify_failure,
    generate_repair_proposal,
    rank_relevant_paths,
    select_relevant_files,
)
from app.project_development import DevelopmentError, generate_project_proposal
from app.project_execution import ExecutionError, ExecutionService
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


class DebugRepairRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    execution_id: str = Field(min_length=1, max_length=80)
    model_id: str = Field(default="auto", min_length=1, max_length=180)


class ApplyDebugRepair(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attempt_id: str = Field(min_length=1, max_length=80)
    approved: bool
    files: list[GeneratedFileChange] = Field(min_length=1, max_length=5)


class RecordDebugValidation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attempt_id: str = Field(min_length=1, max_length=80)
    execution_id: str = Field(min_length=1, max_length=80)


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


def _execution_service(request: Request) -> ExecutionService:
    service = request.app.state.project_execution_service
    if not isinstance(service, ExecutionService):
        raise HTTPException(
            status_code=503,
            detail={"code": "execution_unavailable", "message": "Execution status is unavailable."},
        )
    return service


def _project_file_sizes(entries: list[dict[str, object]]) -> dict[str, int]:
    found: dict[str, int] = {}
    for entry in entries:
        if entry.get("type") == "file" and isinstance(entry.get("path"), str):
            found[str(entry["path"])] = int(entry.get("size_bytes", 0))
        elif entry.get("type") == "directory" and isinstance(entry.get("children"), list):
            found.update(_project_file_sizes(entry["children"]))
    return found


def _execution_failure(error: ExecutionError) -> HTTPException:
    return HTTPException(
        status_code=error.status_code,
        detail={"code": error.code, "message": error.message},
    )


def _debug_failure(error: DebuggingError | ProjectError) -> HTTPException:
    return HTTPException(
        status_code=error.status_code,
        detail={"code": error.code, "message": error.message},
    )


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


@router.post("/{project_id}/debug/propose")
async def propose_debug_repair(
    project_id: str, payload: DebugRepairRequest, request: Request
) -> dict[str, object]:
    """Use failed sandbox evidence to produce a bounded, non-applied source patch."""
    projects = _service(request)
    executor = _execution_service(request)
    try:
        execution = await executor.get(payload.execution_id)
    except ExecutionError as error:
        raise _execution_failure(error) from None
    if execution.project_id != project_id:
        raise HTTPException(
            status_code=404,
            detail={"code": "execution_not_found", "message": "The execution was not found."},
        )
    if execution.operation not in {"build", "test"} or execution.status != "failed":
        raise HTTPException(
            status_code=409,
            detail={
                "code": "execution_not_repairable",
                "message": "Only failed build/test runs can start a repair attempt.",
            },
        )
    try:
        failure = classify_failure(execution.operation, execution.logs, execution.error)
        failure["operation"] = execution.operation
        failure["runtime"] = execution.runtime
        tree = projects.tree(project_id)
        sizes = _project_file_sizes(tree["entries"])
        ranked_paths, _ = rank_relevant_paths(list(sizes), failure["diagnostic"])
        context: dict[str, str] = {}
        for path in ranked_paths:
            if sizes[path] > 8_000:
                continue
            try:
                context[path] = projects.read_file(project_id, path)["content"]
            except ProjectError:
                continue
        selected_paths, repairable_paths = select_relevant_files(context, failure["diagnostic"])
        context = {path: context[path] for path in selected_paths}
    except (DebuggingError, ProjectError) as error:
        raise _debug_failure(error) from None

    expected_checks = [execution.operation]
    if execution.operation == "build":
        if execution.runtime == "python":
            has_test_files = (
                any(path.startswith("tests/") for path in sizes)
                and "source/requirements.txt" in sizes
            )
        else:
            has_test_files = False
            if (
                "source/package.json" in sizes
                and "source/package-lock.json" in sizes
                and sizes["source/package.json"] <= 8_000
            ):
                try:
                    package_json = json.loads(
                        projects.read_file(project_id, "source/package.json")["content"]
                    )
                    has_test_files = (
                        isinstance(package_json, dict)
                        and isinstance(package_json.get("scripts"), dict)
                        and isinstance(package_json["scripts"].get("test"), str)
                        and bool(package_json["scripts"]["test"].strip())
                    )
                except (ProjectError, json.JSONDecodeError):
                    has_test_files = False
        if has_test_files:
            expected_checks.append("test")

    attempt_id = str(uuid4())
    try:
        projects.begin_debug_attempt(
            project_id,
            attempt_id=attempt_id,
            execution_id=execution.id,
            signature=failure["signature"],
            category=failure["category"],
            operation=execution.operation,
            runtime=execution.runtime,
            expected_checks=expected_checks,
            max_attempts=request.app.state.settings.debug_max_attempts,
        )
    except ProjectError as error:
        raise _debug_failure(error) from None

    scope = UsageScope(
        scope_id=f"project:{project_id}:debug:{attempt_id}", operation="project_debugging"
    )
    provider = None
    try:
        provider = ProviderRegistry(request.app.state.database, request.app.state.settings).create(
            payload.model_id,
            role="complex",
            complexity_text=failure["diagnostic"],
            scope=scope,
            require_tools=True,
        )
        proposal = await generate_repair_proposal(
            provider,
            failure=failure,
            selected_files=context,
            repairable_paths=repairable_paths,
            max_file_bytes=projects.max_file_bytes,
        )
        material = json.dumps(
            sorted((item["path"], item["content"]) for item in proposal["files"]),
            ensure_ascii=False,
            separators=(",", ":"),
        )
        proposal["attempt"] = projects.register_debug_proposal(
            project_id,
            attempt_id=attempt_id,
            patch_digest=hashlib.sha256(material.encode("utf-8")).hexdigest(),
            paths=[item["path"] for item in proposal["files"]],
        )
        proposal["max_attempts"] = request.app.state.settings.debug_max_attempts
        return proposal
    except (DebuggingError, ProjectError) as error:
        projects.fail_debug_generation(project_id, attempt_id)
        raise _debug_failure(error) from None
    except ProviderFailure as error:
        projects.fail_debug_generation(project_id, attempt_id)
        raise HTTPException(
            status_code=502, detail={"code": error.code, "message": error.message}
        ) from None
    finally:
        if provider is not None:
            await provider.close()


@router.get("/{project_id}/debug/history")
def get_debug_history(project_id: str, request: Request) -> dict[str, object]:
    return {
        "items": _call(lambda: _service(request).debug_history(project_id)),
        "max_attempts": request.app.state.settings.debug_max_attempts,
    }


@router.post("/{project_id}/debug/apply")
def apply_debug_repair(
    project_id: str, payload: ApplyDebugRepair, request: Request
) -> dict[str, object]:
    if not payload.approved:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "approval_required",
                "message": "Explicit approval is required before applying a repair.",
            },
        )
    changes = [item.model_dump(exclude_none=True) for item in payload.files]
    return _call(
        lambda: _service(request).apply_debug_repair(
            project_id, attempt_id=payload.attempt_id, changes=changes
        )
    )


@router.post("/{project_id}/debug/validate")
async def record_debug_validation(
    project_id: str, payload: RecordDebugValidation, request: Request
) -> dict[str, object]:
    projects = _service(request)
    executor = _execution_service(request)
    try:
        execution = await executor.get(payload.execution_id)
    except ExecutionError as error:
        raise _execution_failure(error) from None
    if execution.project_id != project_id:
        raise HTTPException(
            status_code=404,
            detail={"code": "execution_not_found", "message": "The execution was not found."},
        )
    if execution.status not in {"cleaned", "failed", "cleanup_failed"}:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "validation_incomplete",
                "message": "Wait for a completed build/test run before recording validation.",
            },
        )
    if execution.operation not in {"build", "test"}:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "validation_operation_invalid",
                "message": "Only build/test results can validate a repair.",
            },
        )
    history = _call(lambda: projects.debug_history(project_id))
    attempt = next((item for item in history if item.get("attempt_id") == payload.attempt_id), None)
    if attempt is None or attempt.get("status") not in {
        "applied",
        "validated",
        "validation_failed",
    }:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "debug_attempt_not_active",
                "message": "No applied repair is awaiting validation.",
            },
        )
    if execution.runtime != attempt.get("runtime", execution.runtime):
        raise HTTPException(
            status_code=422,
            detail={
                "code": "validation_runtime_mismatch",
                "message": "Use the same runtime as the failed run.",
            },
        )
    if execution.id == attempt.get("execution_id") or execution.created_at <= attempt.get(
        "applied_at", ""
    ):
        raise HTTPException(
            status_code=409,
            detail={
                "code": "validation_run_stale",
                "message": "Validation must use a new run started after the repair was applied.",
            },
        )
    if execution.operation not in attempt.get("expected_checks", []):
        raise HTTPException(
            status_code=422,
            detail={
                "code": "unexpected_validation",
                "message": "This operation is not a required validation check.",
            },
        )
    old_runs = attempt.get("validation_runs", {})
    if any(item.get("execution_id") == execution.id for item in old_runs.values()):
        raise HTTPException(
            status_code=409,
            detail={
                "code": "validation_run_reused",
                "message": "This execution was already recorded.",
            },
        )
    passed = execution.status == "cleaned" and execution.exit_code == 0
    validation_signature = None
    failure_summary = None
    if not passed and execution.status == "failed":
        try:
            validation_failure = classify_failure(
                execution.operation, execution.logs, execution.error
            )
            validation_signature = validation_failure["signature"]
            failure_summary = validation_failure["summary"]
        except DebuggingError:
            pass
    try:
        result = projects.record_debug_validation(
            project_id,
            attempt_id=payload.attempt_id,
            operation=execution.operation,
            execution_id=execution.id,
            passed=passed,
            signature=validation_signature,
        )
    except ProjectError as error:
        raise _debug_failure(error) from None
    result["failure_summary"] = failure_summary
    result["execution_status"] = "executed"
    result["verification_status"] = (
        "verified" if result["all_checks_passed"] else "failed" if not passed else "incomplete"
    )
    return result


@router.get("/{project_id}/export")
def export_project(project_id: str, request: Request) -> Response:
    data = _call(lambda: _service(request).export_zip(project_id))
    return Response(
        data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="project-{project_id}.zip"'},
    )
