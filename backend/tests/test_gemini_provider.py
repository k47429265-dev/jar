"""Gemini OpenAI-compatible adapter contract tests with a fake SDK client."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import app.chat as chat_module
import pytest
from app.chat import (
    ChatDelta,
    GeminiOpenAICompatibleProvider,
    ProviderFailure,
    ProviderToolResponse,
)


class _FakeMessage(SimpleNamespace):
    def model_dump(self, *, mode: str, exclude_none: bool) -> dict[str, Any]:
        del mode, exclude_none
        return {
            "role": self.role,
            "content": self.content,
            "tool_calls": [
                {
                    "id": tool_call.id,
                    "type": "function",
                    "function": {
                        "name": tool_call.function.name,
                        "arguments": tool_call.function.arguments,
                    },
                }
                for tool_call in self.tool_calls
            ],
        }


class _FakeStream:
    def __init__(self, chunks: list[object]) -> None:
        self.chunks = chunks

    def __aiter__(self) -> AsyncIterator[object]:
        async def iterate() -> AsyncIterator[object]:
            for chunk in self.chunks:
                yield chunk

        return iterate()


class _FakeCompletions:
    def __init__(
        self, *, response: object | None = None, stream: _FakeStream | None = None
    ) -> None:
        self.response = response
        self.stream_response = stream
        self.calls: list[dict[str, object]] = []

    async def create(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        if kwargs.get("stream"):
            assert self.stream_response is not None
            return self.stream_response
        assert self.response is not None
        return self.response


class _FakeAsyncOpenAI:
    instance: _FakeAsyncOpenAI | None = None

    def __init__(self, **kwargs: object) -> None:
        self.options = kwargs
        self.completions = _FakeCompletions()
        self.chat = SimpleNamespace(completions=self.completions)
        self.closed = False
        type(self).instance = self

    async def close(self) -> None:
        self.closed = True


def _choice(
    *, content: str | None = None, tool_calls: list[object] | None = None, finish: str | None = None
):
    return SimpleNamespace(
        delta=SimpleNamespace(
            content=content,
            tool_calls=tool_calls or [],
        ),
        finish_reason=finish,
    )


def test_gemini_completion_translates_tools_usage_and_continuation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_module, "AsyncOpenAI", _FakeAsyncOpenAI)
    provider = GeminiOpenAICompatibleProvider("controlled-test-key", max_output_tokens=700)
    client = _FakeAsyncOpenAI.instance
    assert client is not None
    assert client.options["api_key"] == "controlled-test-key"
    assert client.options["base_url"] == GeminiOpenAICompatibleProvider.BASE_URL

    function_call = SimpleNamespace(
        id="call-1",
        function=SimpleNamespace(name="calculator", arguments='{"expression":"2+2"}'),
    )
    message = _FakeMessage(role="assistant", content="Calculating.", tool_calls=[function_call])
    client.completions.response = SimpleNamespace(
        choices=[SimpleNamespace(message=message)],
        usage=SimpleNamespace(
            prompt_tokens=21,
            completion_tokens=5,
            prompt_tokens_details=SimpleNamespace(cached_tokens=4),
        ),
    )
    input_items = [
        {"role": "user", "content": "2+2"},
        {"type": "function_call_output", "call_id": "call-0", "output": "{}"},
    ]
    tools = [
        {
            "type": "function",
            "name": "calculator",
            "description": "Calculate a bounded expression.",
            "parameters": {"type": "object", "properties": {"expression": {"type": "string"}}},
            "strict": True,
        }
    ]
    result = asyncio.run(provider.complete_with_tools(input_items, "gemini-3.6-flash", tools))

    assert result.text == "Calculating."
    assert result.calls[0].call_id == "call-1"
    assert result.calls[0].name == "calculator"
    assert result.usage.input_tokens == 21
    assert result.usage.cached_input_tokens == 4
    request = client.completions.calls[0]
    assert request["messages"] == [
        {"role": "user", "content": "2+2"},
        {"role": "tool", "tool_call_id": "call-0", "content": "{}"},
    ]
    assert request["tools"] == [
        {
            "type": "function",
            "function": {
                "name": "calculator",
                "description": "Calculate a bounded expression.",
                "parameters": tools[0]["parameters"],
            },
        }
    ]
    assert request["max_tokens"] == 700
    assert result.continuation_items[0]["type"] == "chat_completion_message"
    asyncio.run(provider.close())
    assert client.closed


def test_gemini_stream_normalizes_text_tool_deltas_and_usage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_module, "AsyncOpenAI", _FakeAsyncOpenAI)
    provider = GeminiOpenAICompatibleProvider("controlled-test-key")
    client = _FakeAsyncOpenAI.instance
    assert client is not None
    tool_delta = SimpleNamespace(
        index=0,
        id="call-2",
        function=SimpleNamespace(name="calculator", arguments='{"expression":"3*3"}'),
    )
    client.completions.stream_response = _FakeStream(
        [
            SimpleNamespace(choices=[_choice(content="Done ")], usage=None),
            SimpleNamespace(choices=[_choice(tool_calls=[tool_delta])], usage=None),
            SimpleNamespace(
                choices=[_choice(finish="tool_calls")],
                usage=SimpleNamespace(
                    prompt_tokens=13,
                    completion_tokens=6,
                    prompt_tokens_details=SimpleNamespace(cached_tokens=2),
                ),
            ),
        ]
    )
    tools = [{"type": "function", "name": "calculator", "parameters": {"type": "object"}}]
    items = asyncio.run(
        _collect(
            provider.stream_with_tools(
                [{"role": "user", "content": "3*3"}], "gemini-3.6-flash", tools
            )
        )
    )

    assert isinstance(items[0], ChatDelta)
    assert items[0].text == "Done "
    assert isinstance(items[1], ProviderToolResponse)
    assert items[1].calls[0].call_id == "call-2"
    assert items[1].calls[0].arguments == '{"expression":"3*3"}'
    assert items[1].usage.input_tokens == 13
    assert items[1].usage.cached_input_tokens == 2
    assert items[1].continuation_items[0]["message"]["tool_calls"][0]["id"] == "call-2"
    assert client.completions.calls[0]["stream_options"] == {"include_usage": True}
    asyncio.run(provider.close())


def test_gemini_stream_rejects_incomplete_tool_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_module, "AsyncOpenAI", _FakeAsyncOpenAI)
    provider = GeminiOpenAICompatibleProvider("controlled-test-key")
    client = _FakeAsyncOpenAI.instance
    assert client is not None
    client.completions.stream_response = _FakeStream(
        [
            SimpleNamespace(
                choices=[
                    _choice(
                        tool_calls=[
                            SimpleNamespace(
                                index=0,
                                id="call-3",
                                function=SimpleNamespace(name="", arguments=""),
                            )
                        ]
                    )
                ],
                usage=None,
            ),
            SimpleNamespace(choices=[_choice(finish="tool_calls")], usage=None),
        ]
    )

    with pytest.raises(ProviderFailure) as error:
        asyncio.run(
            _collect(
                provider.stream_with_tools(
                    [{"role": "user", "content": "request"}],
                    "gemini-3.6-flash",
                    [],
                )
            )
        )
    assert error.value.code == "invalid_tool_call"
    asyncio.run(provider.close())


async def _collect(stream: AsyncIterator[object]) -> list[object]:
    return [item async for item in stream]
