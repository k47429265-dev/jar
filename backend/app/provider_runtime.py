"""Model resolution, provider construction, optional failover and metered calls."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Sequence
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.chat import (
    ChatDelta,
    ChatFinished,
    ChatTurn,
    GeminiOpenAICompatibleProvider,
    OpenAIResponsesProvider,
    ProviderFailure,
    ProviderToolResponse,
    TokenUsage,
)
from app.config import Settings
from app.costs import (
    CostManager,
    ModelChoice,
    UsageScope,
    active_price,
    effective_role,
    resolve_model,
    utc_now,
)
from app.database import Database
from app.models import UsagePolicy

logger = logging.getLogger("jarvis.provider_runtime")


def _provider_key(settings: Settings, provider: str) -> str:
    if provider == "openai" and settings.openai_api_key:
        return settings.openai_api_key.get_secret_value()
    if provider == "gemini" and settings.gemini_api_key and settings.gemini_paid_billing_confirmed:
        return settings.gemini_api_key.get_secret_value()
    raise ProviderFailure("provider_not_configured", "The selected provider is not configured.")


def _transient(exc: BaseException) -> bool:
    return isinstance(exc, ProviderFailure) and exc.code in {
        "provider_unavailable",
        "provider_rate_limited",
    }


class MeteredProvider:
    """Apply local reservation/settlement to every provider operation."""

    def __init__(
        self,
        raw: Any,
        choice: ModelChoice,
        manager: CostManager,
        scope: UsageScope,
        *,
        output_limit: int,
        fallback: MeteredProvider | None = None,
    ) -> None:
        self.raw = raw
        self.choice = choice
        self.manager = manager
        self.scope = scope
        self.output_limit = output_limit
        self.fallback = fallback
        self.used_choice = choice

    async def close(self) -> None:
        providers = [self.raw]
        if self.fallback is not None:
            providers.append(self.fallback.raw)
        for provider in providers:
            closer = getattr(provider, "close", None)
            if closer:
                try:
                    await closer()
                except Exception:
                    logger.warning("provider client close failed")

    def _reserve(self, input_items: Any, tools: Any):
        return self.manager.reserve(self.choice, self.scope, input_items, tools)

    def _finish(
        self,
        reservation: Any,
        usage: TokenUsage | None,
        started: datetime,
        error_code: str | None = None,
    ) -> None:
        self.manager.settle(
            reservation,
            usage,
            started_at=started,
            error_code=error_code,
        )

    async def complete_with_tools(
        self,
        input_items: Sequence[dict[str, object]],
        model: str,
        tools: Sequence[dict[str, object]],
    ) -> ProviderToolResponse:
        del model
        reservation = self._reserve(input_items, tools)
        started = utc_now()
        try:
            response = await self.raw.complete_with_tools(input_items, self.choice.model_id, tools)
        except BaseException as exc:
            code = getattr(
                exc,
                "code",
                "request_cancelled"
                if isinstance(exc, asyncio.CancelledError)
                else "provider_error",
            )
            self._finish(reservation, None, started, code)
            if self.fallback is not None and _transient(exc):
                self.used_choice = self.fallback.choice
                return await self.fallback.complete_with_tools(
                    input_items, self.fallback.choice.model_id, tools
                )
            raise
        self._finish(reservation, response.usage, started)
        return response

    async def stream_with_tools(
        self,
        input_items: Sequence[dict[str, object]],
        model: str,
        tools: Sequence[dict[str, object]],
    ) -> AsyncIterator[ChatDelta | ProviderToolResponse]:
        del model
        reservation = self._reserve(input_items, tools)
        started = utc_now()
        usage: TokenUsage | None = None
        emitted_text = False
        try:
            if hasattr(self.raw, "stream_with_tools"):
                async for item in self.raw.stream_with_tools(
                    input_items, self.choice.model_id, tools
                ):
                    if isinstance(item, ChatDelta):
                        emitted_text = emitted_text or bool(item.text)
                    if isinstance(item, ProviderToolResponse):
                        usage = item.usage
                    yield item
            elif hasattr(self.raw, "complete_with_tools"):
                result = await self.raw.complete_with_tools(
                    input_items, self.choice.model_id, tools
                )
                usage = result.usage
                yield result
            else:
                turns = [
                    ChatTurn(item["role"], str(item.get("content", "")))
                    for item in input_items
                    if item.get("role") in {"user", "assistant"}
                ]
                async for item in self.raw.stream(turns, self.choice.model_id):
                    if isinstance(item, ChatDelta):
                        emitted_text = emitted_text or bool(item.text)
                        yield item
                    elif isinstance(item, ChatFinished):
                        usage = item.usage
                yield ProviderToolResponse("", (), usage or TokenUsage())
        except BaseException as exc:
            code = getattr(
                exc,
                "code",
                "request_cancelled"
                if isinstance(exc, asyncio.CancelledError)
                else "provider_error",
            )
            self._finish(reservation, usage, started, code)
            if self.fallback is not None and not emitted_text and _transient(exc):
                self.used_choice = self.fallback.choice
                async for item in self.fallback.stream_with_tools(
                    input_items, self.fallback.choice.model_id, tools
                ):
                    yield item
                return
            raise
        self._finish(reservation, usage, started)

    async def stream(
        self, turns: Sequence[ChatTurn], model: str
    ) -> AsyncIterator[ChatDelta | ChatFinished]:
        del model
        input_items = [{"role": turn.role, "content": turn.content} for turn in turns]
        reservation = self._reserve(input_items, [])
        started = utc_now()
        usage: TokenUsage | None = None
        emitted_text = False
        try:
            async for item in self.raw.stream(turns, self.choice.model_id):
                if isinstance(item, ChatDelta):
                    emitted_text = emitted_text or bool(item.text)
                if isinstance(item, ChatFinished):
                    usage = item.usage
                yield item
        except BaseException as exc:
            code = getattr(
                exc,
                "code",
                "request_cancelled"
                if isinstance(exc, asyncio.CancelledError)
                else "provider_error",
            )
            self._finish(reservation, usage, started, code)
            if self.fallback is not None and not emitted_text and _transient(exc):
                self.used_choice = self.fallback.choice
                async for item in self.fallback.stream(turns, self.fallback.choice.model_id):
                    yield item
                return
            raise
        self._finish(reservation, usage, started)


class ProviderRegistry:
    """Resolve user overrides/logical roles into allowlisted, priced, metered adapters."""

    def __init__(self, database: Database, settings: Settings) -> None:
        self.database = database
        self.settings = settings
        self.costs = CostManager(database)

    def _raw_provider(self, choice: ModelChoice, output_limit: int) -> Any:
        key = _provider_key(self.settings, choice.provider)
        if choice.provider == "openai":
            return OpenAIResponsesProvider(key, max_output_tokens=output_limit)
        if choice.provider == "gemini":
            return GeminiOpenAICompatibleProvider(key, max_output_tokens=output_limit)
        raise ProviderFailure("provider_not_configured", "The selected provider is not supported.")

    def _resolve(
        self,
        session: Session,
        requested_id: str,
        *,
        role: str,
        complexity_text: str,
        require_tools: bool,
    ) -> tuple[ModelChoice, int, bool, str | None]:
        choice = resolve_model(
            session,
            self.settings,
            requested_id,
            role=role,
            complexity_text=complexity_text,
            require_tools=require_tools,
        )
        active_price(session, choice)
        policy = session.get(UsagePolicy, 1)
        if policy is None:
            raise ProviderFailure("budget_not_configured", "Set a budget before using a provider.")
        output_limit = min(policy.max_output_tokens, choice.max_output_tokens)
        fallback_id: str | None = None
        if policy.fallback_enabled:
            configured = json.loads(policy.fallback_models_json or "{}")
            routing_role = effective_role(role, complexity_text, policy.complexity_threshold)
            fallback_id = configured.get(routing_role)
        return choice, output_limit, bool(policy.fallback_enabled), fallback_id

    def create(
        self,
        requested_id: str,
        *,
        role: str,
        complexity_text: str,
        scope: UsageScope,
        require_tools: bool = False,
    ) -> MeteredProvider:
        session = self.database.session_factory()
        try:
            choice, output_limit, fallback_enabled, fallback_id = self._resolve(
                session,
                requested_id,
                role=role,
                complexity_text=complexity_text,
                require_tools=require_tools,
            )
            raw = self._raw_provider(choice, output_limit)
            fallback = None
            if fallback_enabled and fallback_id and fallback_id != choice.qualified_id:
                try:
                    fallback_choice, fallback_limit, _, _ = self._resolve(
                        session,
                        fallback_id,
                        role=role,
                        complexity_text=complexity_text,
                        require_tools=require_tools,
                    )
                    policy = session.get(UsagePolicy, 1)
                    fallback_role = effective_role(
                        role,
                        complexity_text,
                        policy.complexity_threshold if policy else 900,
                    )
                    if fallback_role not in fallback_choice.roles:
                        raise ProviderFailure(
                            "model_role_unsupported",
                            "The configured fallback is not assigned to the requested model role.",
                        )
                    if fallback_choice.privacy_class != choice.privacy_class:
                        logger.warning("configured fallback has a different privacy classification")
                    else:
                        fallback = MeteredProvider(
                            self._raw_provider(fallback_choice, fallback_limit),
                            fallback_choice,
                            self.costs,
                            scope,
                            output_limit=fallback_limit,
                        )
                except ProviderFailure:
                    # An invalid, unconfigured, unpriced, or privacy-ineligible fallback is
                    # blocked rather than silently bypassed.
                    logger.warning("configured fallback model is not currently eligible")
            return MeteredProvider(
                raw,
                choice,
                self.costs,
                scope,
                output_limit=output_limit,
                fallback=fallback,
            )
        finally:
            session.close()

    def resolve_choice(
        self,
        requested_id: str,
        *,
        role: str,
        complexity_text: str,
        require_tools: bool = False,
    ) -> ModelChoice:
        session = self.database.session_factory()
        try:
            choice = resolve_model(
                session,
                self.settings,
                requested_id,
                role=role,
                complexity_text=complexity_text,
                require_tools=require_tools,
            )
            active_price(session, choice)
            return choice
        finally:
            session.close()

    def model_choices(self) -> list[ModelChoice]:
        from app.costs import list_model_choices

        session = self.database.session_factory()
        try:
            return list_model_choices(session, self.settings)
        finally:
            session.close()
