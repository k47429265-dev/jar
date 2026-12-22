"""Explicit local memory and document knowledge API."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api import get_session
from app.memory import MAX_UPLOAD_BYTES, KnowledgeInputError, MemoryKnowledgeService

router = APIRouter(prefix="/api/v1")
SessionDependency = Annotated[Session, Depends(get_session)]


class MemoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: str = Field(min_length=1, max_length=24)
    content: str = Field(min_length=1, max_length=4000)


def _memory(entry: object) -> dict[str, object]:
    return {
        "id": entry.id,
        "category": entry.category,
        "scope_type": entry.scope_type,
        "scope_id": entry.scope_id,
        "content": entry.content,
        "created_at": entry.created_at,
        "updated_at": entry.updated_at,
    }  # type: ignore[attr-defined]


async def _bounded_upload(request: Request) -> bytes:
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_UPLOAD_BYTES:
        raise KnowledgeInputError("The document must be no larger than 10 MiB.")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_UPLOAD_BYTES:
            raise KnowledgeInputError("The document must be no larger than 10 MiB.")
    return bytes(body)


def _document(document: object) -> dict[str, object]:
    return {
        "id": document.id,
        "filename": document.filename,
        "media_type": document.media_type,
        "scope_type": document.scope_type,
        "scope_id": document.scope_id,
        "created_at": document.created_at,
        "chunk_count": len(document.chunks),
    }  # type: ignore[attr-defined]


@router.get("/memory")
def list_memory(
    session: SessionDependency,
    q: str = Query(default="", max_length=300),
    scope_type: str = Query(default="user"),
    scope_id: str | None = None,
) -> dict[str, object]:
    return {
        "items": [
            _memory(item)
            for item in MemoryKnowledgeService(session).list_memories(q, scope_type, scope_id)
        ]
    }


@router.post("/memory", status_code=status.HTTP_201_CREATED)
def create_memory(payload: dict[str, object], session: SessionDependency) -> dict[str, object]:
    entry = MemoryKnowledgeService(session).create_memory(
        str(payload.get("category", "")),
        str(payload.get("content", "")),
        str(payload.get("scope_type", "user")),
        payload.get("scope_id") if isinstance(payload.get("scope_id"), str) else None,
    )
    return _memory(entry)


@router.patch("/memory/{memory_id}")
def update_memory(
    memory_id: str, payload: MemoryUpdate, session: SessionDependency
) -> dict[str, object]:
    entry = MemoryKnowledgeService(session).update_memory(
        memory_id, payload.content, payload.category
    )
    if entry is None:
        raise HTTPException(status_code=404, detail="Memory not found.")
    return _memory(entry)


@router.delete("/memory/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(memory_id: str, session: SessionDependency) -> Response:
    MemoryKnowledgeService(session).delete_memory(memory_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/knowledge/documents")
def list_documents(
    session: SessionDependency, scope_type: str = Query(default="user"), scope_id: str | None = None
) -> dict[str, object]:
    return {
        "items": [
            _document(item)
            for item in MemoryKnowledgeService(session).list_documents(scope_type, scope_id)
        ]
    }


@router.post("/knowledge/documents", status_code=status.HTTP_201_CREATED)
async def upload_document(
    request: Request,
    session: SessionDependency,
    filename: str = Query(min_length=1, max_length=255),
    scope_type: str = Query(default="user"),
    scope_id: str | None = None,
) -> dict[str, object]:
    data = await _bounded_upload(request)
    document = MemoryKnowledgeService(session).add_document(filename, data, scope_type, scope_id)
    return _document(document)


@router.get("/knowledge/search")
def search_knowledge(
    session: SessionDependency,
    q: str = Query(min_length=1, max_length=1000),
    scope_type: str = "user",
    scope_id: str | None = None,
    limit: int = Query(default=5, ge=1, le=10),
) -> dict[str, object]:
    return {
        "items": MemoryKnowledgeService(session).search_documents(q, scope_type, scope_id, limit)
    }


@router.delete("/knowledge/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: str, session: SessionDependency) -> Response:
    MemoryKnowledgeService(session).delete_document(document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/knowledge/documents/{document_id}/reindex")
async def reindex_document(
    document_id: str, request: Request, session: SessionDependency
) -> dict[str, object]:
    from datetime import UTC, datetime
    from uuid import uuid4

    from app.memory import _chunk_records, extract_document
    from app.models import KnowledgeChunk, KnowledgeDocument

    document = session.get(KnowledgeDocument, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    data = await _bounded_upload(request)
    records = extract_document(document.filename, data)
    import hashlib

    document.sha256 = hashlib.sha256(data).hexdigest()
    document.chunks.clear()
    document.chunks.extend(
        KnowledgeChunk(id=str(uuid4()), ordinal=index, source_location=location, content=text)
        for index, (location, text) in enumerate(_chunk_records(records))
    )
    document.created_at = datetime.now(UTC)
    session.commit()
    return _document(document)
