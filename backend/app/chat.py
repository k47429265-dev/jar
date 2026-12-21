"""Provider-neutral chat contracts and the first OpenAI Responses adapter."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from openai import (
    APIConnectionError,
    APITimeoutError,
    AsyncOpenAI,
    AuthenticationError,
    OpenAIError,
    PermissionDeniedError,
    RateLimitError,
)

logger = logging.getLogger("jarvis.chat")


@dataclass(frozen=True)
class ChatTurn:
    """A normalized user or assistant turn passed to any provider adapter."""

    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class TokenUsage:
    """Provider-independent token counts; absent when the provider omits usage."""

    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class ChatDelta:
    """One safe text chunk from the selected model."""

    text: str


@dataclass(frozen=True)
class ChatFinished:
    """Provider completion metadata normalized for the application."""

    usage: TokenUsage


@dataclass(frozen=True)
class ProviderFunctionCall:
    """Structured function request from a completed Responses API result."""

    call_id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class ProviderToolResponse:
    """One completed provider turn, with text and structured function requests."""

    text: str
    calls: tuple[ProviderFunctionCall, ...]
    usage: TokenUsage
    continuation_items: tuple[dict[str, object], ...] = ()


def build_bounded_context(
    turns: Sequence[ChatTurn], *, max_turns: int = 30, max_characters: int = 60_000
) -> list[ChatTurn]:
    """Keep the newest complete turns within count and approximate input-size limits."""
    if max_turns < 1 or max_characters < 1:
        raise ValueError("Context bounds must be positive")
    selected: list[ChatTurn] = []
    character_count = 0
    for turn in reversed(turns[-max_turns:]):
        if selected and character_count + len(turn.content) > max_characters:
            break
        content = turn.content[-max_characters:] if not selected else turn.content
        selected.append(ChatTurn(role=turn.role, content=content))
        character_count += len(content)
    return list(reversed(selected))


class ProviderFailure(Exception):
    """A provider error with a stable application-owned error code and message."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class ChatProvider(Protocol):
    """Replaceable provider contract: normalize turns and yield deltas then finish."""

    def stream(
        self, turns: Sequence[ChatTurn], model: str
    ) -> AsyncIterator[ChatDelta | ChatFinished]: ...


class OpenAIResponsesProvider:
    """Official OpenAI Async SDK adapter using the Responses streaming API."""

    def __init__(self, api_key: str, *, max_attempts: int = 2) -> None:
        self._client = AsyncOpenAI(api_key=api_key, max_retries=0, timeout=60.0)
        self._max_attempts = max(1, max_attempts)

    async def close(self) -> None:
        """Release the SDK's asynchronous HTTP resources after one request."""
        await self._client.close()

    async def stream_with_tools(
        self,
        input_items: Sequence[dict[str, object]],
        model: str,
        tools: Sequence[dict[str, object]],
    ) -> AsyncIterator[ChatDelta | ProviderToolResponse]:
        """Retry only a pre-output transient failure, then stream one tool-enabled turn."""
        for attempt in range(self._max_attempts):
            emitted_text = False
            try:
                async for item in self._stream_with_tools_once(input_items, model, tools):
                    if isinstance(item, ChatDelta):
                        emitted_text = True
                    yield item
                return
            except asyncio.CancelledError:
                raise
            except ProviderFailure as exc:
                if (
                    attempt + 1 < self._max_attempts
                    and not emitted_text
                    and exc.code in {"provider_unavailable", "provider_rate_limited"}
                ):
                    await asyncio.sleep(0.25 * (attempt + 1))
                    continue
                raise

    async def _stream_with_tools_once(
        self,
        input_items: Sequence[dict[str, object]],
        model: str,
        tools: Sequence[dict[str, object]],
    ) -> AsyncIterator[ChatDelta | ProviderToolResponse]:
        """Stream text while collecting validated structured function-call items."""
        completed = False
        streamed_text = False
        try:
            stream = await self._client.responses.create(
                model=model,
                input=list(input_items),
                tools=list(tools),
                tool_choice="auto",
                stream=True,
                store=False,
                max_output_tokens=4096,
            )
            async for event in stream:
                if event.type == "response.output_text.delta":
                    text = getattr(event, "delta", "")
                    if text:
                        streamed_text = True
                        yield ChatDelta(text=text)
                elif event.type in {"response.failed", "error", "response.incomplete"}:
                    raise ProviderFailure(
                        "response_incomplete",
                        "The model response was interrupted before it was complete.",
                    )
                elif event.type == "response.completed":
                    completed = True
                    response = event.response
                    if getattr(response, "status", "completed") != "completed":
                        raise ProviderFailure(
                            "response_incomplete",
                            "The model response was interrupted before it was complete.",
                        )
                    output = getattr(response, "output", ()) or ()
                    calls: list[ProviderFunctionCall] = []
                    text_parts: list[str] = []
                    for item in output:
                        item_type = getattr(item, "type", None)
                        if item_type == "function_call":
                            call_id = getattr(item, "call_id", None)
                            name = getattr(item, "name", None)
                            arguments = getattr(item, "arguments", None)
                            if not all(
                                isinstance(value, str) and value
                                for value in (call_id, name, arguments)
                            ):
                                raise ProviderFailure(
                                    "invalid_tool_call",
                                    "The model returned an invalid tool request.",
                                )
                            calls.append(ProviderFunctionCall(call_id, name, arguments))
                        elif item_type == "message":
                            for content in getattr(item, "content", ()) or ():
                                if getattr(content, "type", None) == "output_text":
                                    text = getattr(content, "text", "")
                                    if text:
                                        text_parts.append(text)
                    usage_data = getattr(response, "usage", None)
                    usage = TokenUsage(
                        input_tokens=getattr(usage_data, "input_tokens", None),
                        output_tokens=getattr(usage_data, "output_tokens", None),
                    )
                    continuation = tuple(
                        item.model_dump(mode="json", exclude_none=True)
                        if hasattr(item, "model_dump")
                        else dict(item)
                        for item in output
                    )
                    yield ProviderToolResponse(
                        text="" if streamed_text else "".join(text_parts),
                        calls=tuple(calls),
                        usage=usage,
                        continuation_items=continuation,
                    )
            if not completed:
                raise ProviderFailure(
                    "response_incomplete",
                    "The model stream ended before a complete response was received.",
                )
        except asyncio.CancelledError:
            raise
        except ProviderFailure:
            raise
        except (AuthenticationError, PermissionDeniedError) as exc:
            logger.warning("OpenAI authentication/permission failure (%s)", type(exc).__name__)
            raise ProviderFailure(
                "provider_authentication", "The AI provider credentials were rejected."
            ) from None
        except RateLimitError as exc:
            logger.warning("OpenAI rate limit failure (%s)", type(exc).__name__)
            raise ProviderFailure(
                "provider_rate_limited", "The AI provider is temporarily rate limited."
            ) from None
        except (APIConnectionError, APITimeoutError) as exc:
            logger.warning("OpenAI connection failure (%s)", type(exc).__name__)
            raise ProviderFailure(
                "provider_unavailable", "The AI provider could not be reached."
            ) from None
        except OpenAIError as exc:
            logger.warning("OpenAI request failure (%s)", type(exc).__name__)
            raise ProviderFailure(
                "provider_error", "The AI provider could not complete this response."
            ) from None
        except Exception as exc:
            logger.error("Unexpected tool-enabled chat stream failure (%s)", type(exc).__name__)
            raise ProviderFailure(
                "provider_error", "The AI provider could not complete this response."
            ) from None

    async def complete_with_tools(
        self,
        input_items: Sequence[dict[str, object]],
        model: str,
        tools: Sequence[dict[str, object]],
    ) -> ProviderToolResponse:
        """Complete one Responses turn with the supplied allowlisted function schemas."""
        try:
            response = await self._client.responses.create(
                model=model,
                input=list(input_items),
                tools=list(tools),
                tool_choice="auto",
                stream=False,
                store=False,
                max_output_tokens=4096,
            )
            if getattr(response, "status", "completed") != "completed":
                raise ProviderFailure(
                    "response_incomplete",
                    "The model response was interrupted before it was complete.",
                )
            output = getattr(response, "output", ()) or ()
            text_parts: list[str] = []
            calls: list[ProviderFunctionCall] = []
            for item in output:
                item_type = getattr(item, "type", None)
                if item_type == "message":
                    for content in getattr(item, "content", ()) or ():
                        if getattr(content, "type", None) == "output_text":
                            text = getattr(content, "text", "")
                            if text:
                                text_parts.append(text)
                elif item_type == "function_call":
                    call_id = getattr(item, "call_id", None)
                    name = getattr(item, "name", None)
                    arguments = getattr(item, "arguments", None)
                    if not all(
                        isinstance(value, str) and value for value in (call_id, name, arguments)
                    ):
                        raise ProviderFailure(
                            "invalid_tool_call",
                            "The model returned an invalid tool request.",
                        )
                    calls.append(
                        ProviderFunctionCall(
                            call_id=call_id,
                            name=name,
                            arguments=arguments,
                        )
                    )
            usage_data = getattr(response, "usage", None)
            usage = TokenUsage(
                input_tokens=getattr(usage_data, "input_tokens", None),
                output_tokens=getattr(usage_data, "output_tokens", None),
            )
            continuation = tuple(
                item.model_dump(mode="json", exclude_none=True)
                if hasattr(item, "model_dump")
                else dict(item)
                for item in output
            )
            return ProviderToolResponse("".join(text_parts), tuple(calls), usage, continuation)
        except asyncio.CancelledError:
            raise
        except ProviderFailure:
            raise
        except (AuthenticationError, PermissionDeniedError) as exc:
            logger.warning("OpenAI authentication/permission failure (%s)", type(exc).__name__)
            raise ProviderFailure(
                "provider_authentication", "The AI provider credentials were rejected."
            ) from None
        except RateLimitError as exc:
            logger.warning("OpenAI rate limit failure (%s)", type(exc).__name__)
            raise ProviderFailure(
                "provider_rate_limited", "The AI provider is temporarily rate limited."
            ) from None
        except (APIConnectionError, APITimeoutError) as exc:
            logger.warning("OpenAI connection failure (%s)", type(exc).__name__)
            raise ProviderFailure(
                "provider_unavailable", "The AI provider could not be reached."
            ) from None
        except OpenAIError as exc:
            logger.warning("OpenAI request failure (%s)", type(exc).__name__)
            raise ProviderFailure(
                "provider_error", "The AI provider could not complete this response."
            ) from None
        except Exception as exc:
            logger.error("Unexpected tool-enabled chat failure (%s)", type(exc).__name__)
            raise ProviderFailure(
                "provider_error", "The AI provider could not complete this response."
            ) from None

    async def stream(
        self, turns: Sequence[ChatTurn], model: str
    ) -> AsyncIterator[ChatDelta | ChatFinished]:
        provider_input = [{"role": turn.role, "content": turn.content} for turn in turns]
        for attempt in range(self._max_attempts):
            emitted_text = False
            completed = False
            usage = TokenUsage()
            try:
                stream = await self._client.responses.create(
                    model=model,
                    input=provider_input,
                    stream=True,
                    store=False,
                    max_output_tokens=4096,
                )
                async for event in stream:
                    if event.type == "response.output_text.delta":
                        delta = getattr(event, "delta", "")
                        if delta:
                            emitted_text = True
                            yield ChatDelta(text=delta)
                    elif event.type == "response.completed":
                        completed = True
                        provider_usage = getattr(event.response, "usage", None)
                        if provider_usage is not None:
                            usage = TokenUsage(
                                input_tokens=getattr(provider_usage, "input_tokens", None),
                                output_tokens=getattr(provider_usage, "output_tokens", None),
                            )
                    elif event.type in {"response.failed", "error"}:
                        raise ProviderFailure(
                            "provider_error", "The AI provider could not complete this response."
                        )
                    elif event.type == "response.incomplete":
                        raise ProviderFailure(
                            "response_incomplete",
                            "The model response was interrupted before it was complete.",
                        )
                if not completed:
                    raise ProviderFailure(
                        "response_incomplete",
                        "The model stream ended before a complete response was received.",
                    )
                yield ChatFinished(usage=usage)
                return
            except asyncio.CancelledError:
                raise
            except ProviderFailure:
                raise
            except (AuthenticationError, PermissionDeniedError) as exc:
                logger.warning("OpenAI authentication/permission failure (%s)", type(exc).__name__)
                raise ProviderFailure(
                    "provider_authentication", "The AI provider credentials were rejected."
                ) from None
            except RateLimitError as exc:
                if attempt + 1 < self._max_attempts and not emitted_text:
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
                logger.warning("OpenAI rate limit failure (%s)", type(exc).__name__)
                raise ProviderFailure(
                    "provider_rate_limited", "The AI provider is temporarily rate limited."
                ) from None
            except (APIConnectionError, APITimeoutError) as exc:
                if attempt + 1 < self._max_attempts and not emitted_text:
                    await asyncio.sleep(0.25 * (attempt + 1))
                    continue
                logger.warning("OpenAI connection failure (%s)", type(exc).__name__)
                raise ProviderFailure(
                    "provider_unavailable", "The AI provider could not be reached."
                ) from None
            except OpenAIError as exc:
                status_code = getattr(exc, "status_code", None)
                if (
                    attempt + 1 < self._max_attempts
                    and not emitted_text
                    and status_code
                    in {
                        500,
                        502,
                        503,
                        504,
                    }
                ):
                    await asyncio.sleep(0.25 * (attempt + 1))
                    continue
                logger.warning("OpenAI request failure (%s)", type(exc).__name__)
                raise ProviderFailure(
                    "provider_error", "The AI provider could not complete this response."
                ) from None
            except Exception as exc:
                # Never log exception text: SDK/network errors may contain request details.
                logger.error("Unexpected chat adapter failure (%s)", type(exc).__name__)
                raise ProviderFailure(
                    "provider_error", "The AI provider could not complete this response."
                ) from None


class FakeChatProvider:
    """Deterministic injectable test adapter; never used by normal app configuration."""

    def __init__(self, deltas: Sequence[str], usage: TokenUsage | None = None) -> None:
        self.deltas = tuple(deltas)
        self.usage = usage or TokenUsage()
        self.received_turns: list[ChatTurn] = []
        self.received_model: str | None = None

    async def stream(
        self, turns: Sequence[ChatTurn], model: str
    ) -> AsyncIterator[ChatDelta | ChatFinished]:
        self.received_turns = list(turns)
        self.received_model = model
        for delta in self.deltas:
            yield ChatDelta(text=delta)
        yield ChatFinished(usage=self.usage)
