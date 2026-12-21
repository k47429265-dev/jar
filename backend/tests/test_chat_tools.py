"""Local fake-provider integration for structured chat tool dispatch."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.chat import (
    ChatDelta,
    OpenAIResponsesProvider,
    ProviderFunctionCall,
    ProviderToolResponse,
    TokenUsage,
)
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient
from pydantic import SecretStr


class FakeToolProvider:
    """Return one structured calculator call, then a final model answer."""

    def __init__(self, _api_key: str, **_kwargs) -> None:
        self.calls = 0

    async def complete_with_tools(
        self,
        input_items: list[dict[str, object]],
        _model: str,
        tools: list[dict[str, object]],
    ) -> ProviderToolResponse:
        self.calls += 1
        if self.calls == 1:
            assert any(tool["name"] == "calculator" for tool in tools)
            return ProviderToolResponse(
                text="",
                calls=(ProviderFunctionCall("call-1", "calculator", '{"expression":"2+2"}'),),
                usage=TokenUsage(input_tokens=10, output_tokens=3),
                continuation_items=(
                    {
                        "type": "function_call",
                        "call_id": "call-1",
                        "name": "calculator",
                        "arguments": '{"expression":"2+2"}',
                    },
                ),
            )
        assert input_items[-1]["type"] == "function_call_output"
        assert '"value":4.0' in str(input_items[-1]["output"])
        return ProviderToolResponse(
            text="Two plus two is four.",
            calls=(),
            usage=TokenUsage(input_tokens=20, output_tokens=6),
        )

    async def close(self) -> None:
        return None


def test_chat_dispatches_structured_function_calls_and_emits_safe_activity(
    database, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.provider_runtime as provider_runtime

    monkeypatch.setattr(provider_runtime, "OpenAIResponsesProvider", FakeToolProvider)
    settings = Settings(
        environment="test",
        log_level="WARNING",
        data_dir=database.data_dir,
        openai_api_key=SecretStr("test-only-key"),
    )
    with TestClient(create_app(settings, database)) as client:
        conversation = client.post("/api/v1/conversations", json={"title": "Tool chat"}).json()
        response = client.post(
            f"/api/v1/conversations/{conversation['id']}/chat",
            json={"content": "What is two plus two?", "model_id": "gpt-6-luna"},
        )
        assert response.status_code == 200
        assert "event: tool_activity" in response.text
        assert '"value": 4.0' in response.text
        assert "event: completed" in response.text
        assert "Two plus two is four." in response.text

        rows = client.get(f"/api/v1/conversations/{conversation['id']}/messages").json()["items"]
        assert rows[-1]["content"] == "Two plus two is four."
        session = database.session_factory()
        try:
            from app.models import ToolAuditRecord
            from sqlalchemy import select

            audit = session.scalar(select(ToolAuditRecord))
            assert audit is not None
            assert audit.tool_name == "calculator"
            assert audit.outcome == "completed"
        finally:
            session.close()


def test_openai_tool_adapter_streams_text_and_returns_structured_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class OutputItem:
        type = "function_call"
        call_id = "call-1"
        name = "calculator"
        arguments = '{"expression":"1+1"}'

        def model_dump(self, **_kwargs: object) -> dict[str, object]:
            return {
                "type": self.type,
                "call_id": self.call_id,
                "name": self.name,
                "arguments": self.arguments,
            }

    class Events:
        def __init__(self) -> None:
            self.items = iter(
                [
                    SimpleNamespace(type="response.output_text.delta", delta="Working. "),
                    SimpleNamespace(
                        type="response.completed",
                        response=SimpleNamespace(
                            status="completed",
                            output=[OutputItem()],
                            usage=SimpleNamespace(input_tokens=4, output_tokens=2),
                        ),
                    ),
                ]
            )

        def __aiter__(self):
            return self

        async def __anext__(self):
            try:
                return next(self.items)
            except StopIteration:
                raise StopAsyncIteration from None

    async def run() -> None:
        provider = OpenAIResponsesProvider("test-only-key")
        create = AsyncMock(return_value=Events())
        monkeypatch.setattr(provider._client.responses, "create", create)
        results = [
            item
            async for item in provider.stream_with_tools(
                [{"role": "user", "content": "calculate"}],
                "test-model",
                [{"type": "function", "name": "calculator"}],
            )
        ]
        assert isinstance(results[0], ChatDelta)
        assert results[0].text == "Working. "
        final = results[1]
        assert isinstance(final, ProviderToolResponse)
        assert final.text == ""
        assert final.calls == (
            ProviderFunctionCall("call-1", "calculator", '{"expression":"1+1"}'),
        )
        assert final.usage.input_tokens == 4
        create.assert_awaited_once()
        await provider.close()

    asyncio.run(run())
