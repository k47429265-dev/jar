"""Versioned model-catalog and conversation-aware streaming chat routes."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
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
from app.models import ToolApproval
from app.schemas import ChatConfigurationRead, ChatRequest, contains_credential_like_value
from app.services import ConversationService, ConversationServiceInterface
from app.sqlalchemy_repositories import (
    SqlAlchemyConversationRepository,
    SqlAlchemyMessageRepository,
)
from app.tool_permissions import ApprovalService, record_tool_outcome
from app.tools import (
    ApprovalGrant,
    ProjectCatalog,
    ToolContext,
    ToolOutcome,
    ToolRequestError,
    create_tool_registry,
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


class ToolApprovalDecision(BaseModel):
    """Human decision for one pending exact-action tool approval."""

    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]


@router.post("/tool-approvals/{approval_id}/decision", tags=["tools"])
def decide_tool_approval(
    approval_id: UUID,
    payload: ToolApprovalDecision,
    request: Request,
) -> dict[str, str]:
    """Record a human decision; this endpoint never executes the requested operation."""
    session = request.app.state.database.session_factory()
    try:
        record = ApprovalService(
            session, ttl_seconds=request.app.state.settings.tool_approval_ttl_seconds
        ).decide(str(approval_id), approve=payload.decision == "approve")
        if record is None:
            raise HTTPException(status_code=404, detail="Approval request was not found.")
        task_id = record.task_id
        if task_id and hasattr(request.app.state, "agent_runtime"):
            request.app.state.agent_runtime.notify_approval(task_id)
        return {"status": record.status}
    finally:
        session.close()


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
                "capabilities": ["text", "streaming", "tools"],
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

    registry = create_tool_registry(settings.enabled_tools)
    context = ToolContext(tuple(settings.approved_workspaces), ProjectCatalog())
    provider_tools = [
        {
            "type": "function",
            "name": definition.name,
            "description": definition.description,
            "parameters": definition.parameters,
            "strict": True,
        }
        for definition in registry.provider_definitions(context)
    ]

    async def response_events() -> AsyncIterator[bytes]:
        text_parts: list[str] = []
        try:
            yield _event("start", {"model_id": chat_request.model_id})
            usage = None
            tool_mode = hasattr(provider, "complete_with_tools") or hasattr(
                provider, "stream_with_tools"
            )
            if not tool_mode:
                # Retain the provider-neutral streaming contract for injected adapters.
                async for item in provider.stream(turns, chat_request.model_id):
                    if isinstance(item, ChatDelta):
                        text_parts.append(item.text)
                        yield _event("delta", {"text": item.text})
                    elif isinstance(item, ChatFinished):
                        usage = item.usage
            else:
                input_items: list[dict[str, object]] = [
                    {"role": turn.role, "content": turn.content} for turn in turns
                ]
            if tool_mode:
                total_tool_calls = 0
                for _round in range(6):
                    if hasattr(provider, "stream_with_tools"):
                        result = None
                        async for provider_item in provider.stream_with_tools(
                            input_items, chat_request.model_id, provider_tools
                        ):
                            if isinstance(provider_item, ChatDelta):
                                text_parts.append(provider_item.text)
                                yield _event("delta", {"text": provider_item.text})
                            else:
                                result = provider_item
                        if result is None:
                            raise ProviderFailure(
                                "response_incomplete",
                                "The model stream ended before a complete response was received.",
                            )
                    else:
                        result = await provider.complete_with_tools(
                            input_items, chat_request.model_id, provider_tools
                        )
                    usage = result.usage
                    if result.text:
                        text_parts.append(result.text)
                        yield _event("delta", {"text": result.text})
                    if not result.calls:
                        break
                    input_items.extend(result.continuation_items)
                    for call in result.calls:
                        total_tool_calls += 1
                        if total_tool_calls > 12:
                            yield _event(
                                "error",
                                {
                                    "code": "tool_limit_reached",
                                    "message": "The response exceeded the tool-call limit.",
                                    "incomplete": bool(text_parts),
                                },
                            )
                            return
                        if not call.call_id:
                            raise ProviderFailure(
                                "invalid_tool_call",
                                "The model returned an invalid tool request.",
                            )
                        try:
                            prepared = registry.prepare(call.name, call.arguments)
                        except ToolRequestError as exc:
                            outcome = ToolOutcome(
                                "failed",
                                code=exc.code,
                                message=exc.message,
                                audit_summary=f"Rejected {call.name[:64]} request safely.",
                            )
                            yield _event(
                                "tool_activity",
                                {
                                    "tool": call.name[:64],
                                    "status": "failed",
                                    "message": outcome.message,
                                },
                            )
                            input_items.append(
                                {
                                    "type": "function_call_output",
                                    "call_id": call.call_id,
                                    "output": json.dumps(
                                        {"error": outcome.code, "message": outcome.message}
                                    ),
                                }
                            )
                            continue

                        decision = registry.permission_engine.authorize(prepared, context)
                        approval_grant: ApprovalGrant | None = None
                        if decision.allowed and decision.requires_approval:
                            approval_session = request.app.state.database.session_factory()
                            try:
                                summary = prepared.definition.summarize(
                                    prepared.parsed_input, context
                                )
                                if contains_credential_like_value(summary):
                                    summary = "Create a limited text file in an approved workspace."
                                approval = ApprovalService(
                                    approval_session,
                                    ttl_seconds=settings.tool_approval_ttl_seconds,
                                ).request(prepared, summary)
                            finally:
                                approval_session.close()
                            expires_at = approval.expires_at.isoformat()
                            yield _event(
                                "tool_approval",
                                {
                                    "approval_id": approval.id,
                                    "tool": prepared.definition.name,
                                    "summary": summary,
                                    "expires_at": expires_at,
                                },
                            )
                            status_value = "pending"
                            deadline = (
                                asyncio.get_running_loop().time()
                                + settings.tool_approval_ttl_seconds
                            )
                            while (
                                status_value == "pending"
                                and asyncio.get_running_loop().time() < deadline
                            ):
                                await asyncio.sleep(0.5)
                                yield b": approval-wait\n\n"
                                poll_session = request.app.state.database.session_factory()
                                try:
                                    record = poll_session.scalar(
                                        select(ToolApproval).where(ToolApproval.id == approval.id)
                                    )
                                    status_value = record.status if record else "expired"
                                finally:
                                    poll_session.close()
                            if status_value == "approved":
                                consume_session = request.app.state.database.session_factory()
                                try:
                                    approval_grant = ApprovalService(
                                        consume_session,
                                        ttl_seconds=settings.tool_approval_ttl_seconds,
                                    ).consume(prepared, approval.id)
                                finally:
                                    consume_session.close()
                            if approval_grant is None:
                                outcome = ToolOutcome(
                                    "denied",
                                    code=f"approval_{status_value}",
                                    message=(
                                        "The requested action was not approved."
                                        if status_value != "expired"
                                        else "The approval request expired."
                                    ),
                                    audit_summary=f"{prepared.definition.name} was not approved.",
                                )
                            else:
                                outcome = await registry.dispatch(
                                    prepared, context, approval=approval_grant
                                )
                        elif not decision.allowed:
                            outcome = ToolOutcome(
                                "denied",
                                code="permission_denied",
                                message=decision.message,
                                audit_summary=f"{prepared.definition.name} denied by policy.",
                            )
                        else:
                            outcome = await registry.dispatch(prepared, context)

                        audit_session = request.app.state.database.session_factory()
                        try:
                            record_tool_outcome(audit_session, prepared, outcome)
                        finally:
                            audit_session.close()
                        activity_summary = prepared.definition.summarize(
                            prepared.parsed_input, context
                        )
                        if contains_credential_like_value(activity_summary):
                            activity_summary = (
                                "A tool operation was requested in an approved scope."
                            )
                        event_payload: dict[str, object] = {
                            "tool": prepared.definition.name,
                            "status": outcome.status,
                            "summary": activity_summary,
                        }
                        if outcome.output is not None:
                            event_payload["result"] = outcome.output.model_dump(mode="json")
                        if outcome.message:
                            event_payload["message"] = outcome.message
                        yield _event("tool_activity", event_payload)
                        function_output = outcome.output_json or json.dumps(
                            {
                                "error": outcome.code or outcome.status,
                                "message": outcome.message or "The operation did not complete.",
                            }
                        )
                        input_items.append(
                            {
                                "type": "function_call_output",
                                "call_id": call.call_id,
                                "output": function_output,
                            }
                        )
                else:
                    yield _event(
                        "error",
                        {
                            "code": "tool_limit_reached",
                            "message": (
                                "The response exceeded the tool-call limit. Try a simpler request."
                            ),
                            "incomplete": bool(text_parts),
                        },
                    )
                    return

            content = "".join(text_parts).strip()
            if not content:
                yield _event(
                    "error",
                    {
                        "code": "empty_response",
                        "message": (
                            "The model returned no final text. Any tool activity is shown above."
                        ),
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
                    input_tokens=usage.input_tokens if usage else None,
                    output_tokens=usage.output_tokens if usage else None,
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
