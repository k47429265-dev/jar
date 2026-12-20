"""Versioned model-catalog and conversation-aware streaming chat routes."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.chat import (
    ChatDelta,
    ChatFinished,
    ChatTurn,
    OpenAIResponsesProvider,
    ProviderFailure,
    build_bounded_context,
)
from app.config import Settings
from app.schemas import ChatConfigurationRead, ChatRequest
from app.services import ConversationService, ConversationServiceInterface
from app.sqlalchemy_repositories import (
    SqlAlchemyConversationRepository,
    SqlAlchemyMessageRepository,
)

logger = logging.getLogger("jarvis.chat.api")
router = APIRouter(prefix="/api/v1")


def _session_dependency(request: Request) -> AsyncIterator[Session]:
    """Yield and close a database session scoped to the HTTP request."""
    session = request.app.state.database.session_factory()
    try:
        yield session
    finally:
        session.close()


def _service(session: Session) -> ConversationServiceInterface:
    return ConversationService(
        unit_of_work=session,
        conversations=SqlAlchemyConversationRepository(session),
        messages=SqlAlchemyMessageRepository(session),
    )


def _event(name: str, payload: dict[str, object]) -> bytes:
    return f"event: {name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode()


@router.get("/chat/configuration", response_model=ChatConfigurationRead, tags=["chat"])
def chat_configuration(request: Request) -> ChatConfigurationRead:
    """Expose model choices and a boolean readiness signal only, never key material."""
    settings: Settings = request.app.state.settings
    models = list(dict.fromkeys(settings.openai_models))
    default_model = settings.openai_model if settings.openai_model in models else models[0]
    return ChatConfigurationRead(
        configured=bool(settings.openai_api_key and settings.openai_api_key.get_secret_value()),
        provider="openai",
        default_model_id=default_model,
        models=[
            {
                "id": model_id,
                "provider": "openai",
                "label": model_id,
                "capabilities": ["text", "streaming"],
            }
            for model_id in models
        ],
    )


@router.post("/conversations/{conversation_id}/chat", tags=["chat"])
def stream_chat(
    conversation_id: UUID,
    payload: ChatRequest,
    request: Request,
    session: Annotated[Session, Depends(_session_dependency)],
) -> StreamingResponse:
    """Persist the user's turn, then stream normalized deltas and save only completion."""
    chat_request = payload
    settings: Settings = request.app.state.settings
    if not settings.openai_api_key or not settings.openai_api_key.get_secret_value():
        raise ProviderFailure(
            "provider_not_configured",
            "Configure OPENAI_API_KEY in the backend environment to use model chat.",
        )
    allowed_models = list(dict.fromkeys(settings.openai_models))
    if chat_request.model_id not in allowed_models:
        raise ProviderFailure("model_not_available", "The selected model is not available.")

    service = _service(session)
    # Save the submitted user turn before opening the provider stream. This remains useful
    # even when the provider is unavailable or the browser cancels generation.
    service.add_message(conversation_id, role="user", content=chat_request.content)
    history = service.list_recent_messages(conversation_id, limit=30)
    turns = build_bounded_context(
        [ChatTurn(role=item.role, content=item.content) for item in history]
    )
    provider = OpenAIResponsesProvider(settings.openai_api_key.get_secret_value())

    async def response_events() -> AsyncIterator[bytes]:
        text_parts: list[str] = []
        try:
            yield _event("start", {"model_id": chat_request.model_id})
            async for item in provider.stream(turns, chat_request.model_id):
                if isinstance(item, ChatDelta):
                    text_parts.append(item.text)
                    yield _event("delta", {"text": item.text})
                elif isinstance(item, ChatFinished):
                    content = "".join(text_parts).strip()
                    if not content:
                        yield _event(
                            "error",
                            {
                                "code": "empty_response",
                                "message": "The model returned an empty response. Try again.",
                                "incomplete": True,
                            },
                        )
                        return
                    persistence_session = request.app.state.database.session_factory()
                    try:
                        saved = _service(persistence_session).add_assistant_response(
                            conversation_id,
                            content=content,
                            model_id=chat_request.model_id,
                            input_tokens=item.usage.input_tokens,
                            output_tokens=item.usage.output_tokens,
                        )
                    finally:
                        persistence_session.close()
                    yield _event(
                        "completed",
                        {
                            "message": {
                                "id": str(saved.id),
                                "conversation_id": str(saved.conversation_id),
                                "role": "assistant",
                                "content": saved.content,
                                "created_at": saved.created_at.isoformat(),
                                "model_id": saved.model_id,
                                "input_tokens": saved.input_tokens,
                                "output_tokens": saved.output_tokens,
                            },
                        },
                    )
        except ProviderFailure as exc:
            yield _event(
                "error",
                {
                    "code": exc.code,
                    "message": exc.message,
                    "incomplete": bool(text_parts),
                },
            )
        except GeneratorExit:
            raise
        except Exception as exc:
            logger.error("chat stream failed (%s)", type(exc).__name__)
            yield _event(
                "error",
                {
                    "code": "chat_unavailable",
                    "message": (
                        "The response could not be completed. Your partial draft was not saved."
                    ),
                    "incomplete": bool(text_parts),
                },
            )
        finally:
            await provider.close()

    return StreamingResponse(
        response_events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "X-Content-Type-Options": "nosniff",
        },
    )
