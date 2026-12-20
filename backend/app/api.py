"""Versioned API routes for persisted conversations and safe preferences."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.database import Database
from app.repositories import SettingsRepository
from app.schemas import (
    ConversationCreate,
    ConversationPage,
    ConversationRead,
    ConversationUpdate,
    MessageCreate,
    MessagePage,
    MessageRead,
    SettingsRead,
    SettingsUpdate,
)
from app.services import (
    ConversationService,
    ConversationServiceInterface,
    SettingsService,
    SettingsServiceInterface,
)
from app.sqlalchemy_repositories import (
    SqlAlchemyConversationRepository,
    SqlAlchemyMessageRepository,
    SqlAlchemySettingsRepository,
)

router = APIRouter(prefix="/api/v1")
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=100_000)]


def get_session(request: Request) -> Iterator[Session]:
    """Yield a request-scoped SQLAlchemy session and always close it."""
    database: Database = request.app.state.database
    with database.session_factory() as session:
        yield session


SessionDependency = Annotated[Session, Depends(get_session)]


def get_conversation_service(session: SessionDependency) -> ConversationServiceInterface:
    """Compose application logic with the SQLAlchemy repository adapters."""
    return ConversationService(
        unit_of_work=session,
        conversations=SqlAlchemyConversationRepository(session),
        messages=SqlAlchemyMessageRepository(session),
    )


def get_settings_service(session: SessionDependency) -> SettingsServiceInterface:
    """Compose safe-settings use cases with their persistence adapter."""
    repository: SettingsRepository = SqlAlchemySettingsRepository(session)
    return SettingsService(unit_of_work=session, repository=repository)


ConversationServiceDependency = Annotated[
    ConversationServiceInterface, Depends(get_conversation_service)
]
SettingsServiceDependency = Annotated[SettingsServiceInterface, Depends(get_settings_service)]


@router.post(
    "/conversations",
    response_model=ConversationRead,
    status_code=status.HTTP_201_CREATED,
    tags=["conversations"],
)
def create_conversation(
    payload: ConversationCreate,
    service: ConversationServiceDependency,
) -> ConversationRead:
    conversation = service.create_conversation(payload.title)
    return ConversationRead.model_validate(conversation)


@router.get("/conversations", response_model=ConversationPage, tags=["conversations"])
def list_conversations(
    service: ConversationServiceDependency,
    limit: Limit = 20,
    offset: Offset = 0,
) -> ConversationPage:
    items, has_more = service.list_conversations(limit, offset)
    return ConversationPage(
        items=[ConversationRead.model_validate(item) for item in items],
        limit=limit,
        offset=offset,
        has_more=has_more,
    )


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationRead,
    tags=["conversations"],
)
def get_conversation(
    conversation_id: UUID,
    service: ConversationServiceDependency,
) -> ConversationRead:
    conversation = service.get_conversation(conversation_id)
    return ConversationRead.model_validate(conversation)


@router.patch(
    "/conversations/{conversation_id}",
    response_model=ConversationRead,
    tags=["conversations"],
)
def rename_conversation(
    conversation_id: UUID,
    payload: ConversationUpdate,
    service: ConversationServiceDependency,
) -> ConversationRead:
    conversation = service.rename_conversation(conversation_id, payload.title)
    return ConversationRead.model_validate(conversation)


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["conversations"],
)
def delete_conversation(conversation_id: UUID, service: ConversationServiceDependency) -> Response:
    service.delete_conversation(conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageRead,
    status_code=status.HTTP_201_CREATED,
    tags=["messages"],
)
def create_message(
    conversation_id: UUID,
    payload: MessageCreate,
    service: ConversationServiceDependency,
) -> MessageRead:
    message = service.add_message(
        conversation_id,
        role=payload.role,
        content=payload.content,
    )
    return MessageRead.model_validate(message)


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=MessagePage,
    tags=["messages"],
)
def list_messages(
    conversation_id: UUID,
    service: ConversationServiceDependency,
    limit: Limit = 50,
    offset: Offset = 0,
) -> MessagePage:
    items, has_more = service.list_messages(conversation_id, limit, offset)
    return MessagePage(
        items=[MessageRead.model_validate(item) for item in items],
        limit=limit,
        offset=offset,
        has_more=has_more,
    )


@router.get("/settings", response_model=SettingsRead, tags=["settings"])
def get_settings(service: SettingsServiceDependency) -> SettingsRead:
    settings = service.get_settings()
    return SettingsRead.model_validate(settings)


@router.patch("/settings", response_model=SettingsRead, tags=["settings"])
def update_settings(
    payload: SettingsUpdate,
    service: SettingsServiceDependency,
) -> SettingsRead:
    values = payload.model_dump(exclude_unset=True)
    settings = service.update_settings(values)
    return SettingsRead.model_validate(settings)
