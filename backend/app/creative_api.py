"""Artifact gallery, bounded creative job, and download endpoints."""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from app.creative import ArtifactKind, CreativeError, CreativeStudioService

router = APIRouter(prefix="/api/v1", tags=["creative-studio"])


class CreativeJobCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: ArtifactKind
    title: str = Field(min_length=1, max_length=160)
    payload: dict[str, object] = Field(default_factory=dict)
    source_artifact_id: str | None = Field(default=None, max_length=36)
    paid_authorized: bool = False


def _service(request: Request) -> CreativeStudioService:
    return request.app.state.creative_studio_service


def _http_error(exc: CreativeError) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code, detail={"code": exc.code, "message": exc.message}
    )


@router.get("/creative/status")
def creative_status(request: Request) -> dict[str, object]:
    return _service(request).provider_status()


@router.post("/creative/jobs", status_code=status.HTTP_202_ACCEPTED)
async def create_creative_job(payload: CreativeJobCreate, request: Request) -> dict[str, object]:
    try:
        job = await _service(request).create_job(
            payload.kind,
            payload.title,
            payload.payload,
            source_artifact_id=payload.source_artifact_id,
            paid_authorized=payload.paid_authorized,
        )
        return job.public()
    except CreativeError as exc:
        raise _http_error(exc) from None


@router.get("/creative/jobs")
def list_creative_jobs(
    request: Request, limit: int = Query(default=50, ge=1, le=100)
) -> dict[str, object]:
    return {"items": [item.public() for item in _service(request).list_jobs(limit)]}


@router.get("/creative/jobs/{job_id}")
def get_creative_job(job_id: str, request: Request) -> dict[str, object]:
    try:
        return _service(request).get_job(job_id).public()
    except CreativeError as exc:
        raise _http_error(exc) from None


@router.post("/creative/jobs/{job_id}/cancel")
async def cancel_creative_job(job_id: str, request: Request) -> dict[str, object]:
    try:
        return (await _service(request).cancel_job(job_id)).public()
    except CreativeError as exc:
        raise _http_error(exc) from None


@router.get("/artifacts")
def list_artifacts(
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100_000),
) -> dict[str, object]:
    service = _service(request)
    items = service.list_artifacts(limit + 1, offset)
    return {
        "items": [item.public() for item in items[:limit]],
        "limit": limit,
        "offset": offset,
        "has_more": len(items) > limit,
    }


@router.get("/artifacts/{artifact_id}")
def get_artifact(artifact_id: str, request: Request) -> dict[str, object]:
    try:
        return _service(request).get_artifact(artifact_id).public()
    except CreativeError as exc:
        raise _http_error(exc) from None


@router.get("/artifacts/{artifact_id}/download")
def download_artifact(artifact_id: str, request: Request) -> Response:
    service = _service(request)
    try:
        artifact = service.get_artifact(artifact_id)
        data = service.read_artifact(artifact_id)
    except CreativeError as exc:
        raise _http_error(exc) from None
    safe_filename = quote(artifact.filename, safe=".-_")
    return Response(
        data,
        media_type=artifact.media_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{safe_filename}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.delete("/artifacts/{artifact_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_artifact(artifact_id: str, request: Request) -> Response:
    try:
        _service(request).delete_artifact(artifact_id)
    except CreativeError as exc:
        raise _http_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
