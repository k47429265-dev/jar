"""Phase 03 fake-provider tests; no network or live model account is used."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Sequence
from types import SimpleNamespace

import httpx2
import pytest
from app.chat import (
    ChatDelta,
    ChatFinished,
    ChatTurn,
    OpenAIResponsesProvider,
    ProviderFailure,
    TokenUsage,
    build_bounded_context,
)
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient
from openai import APIConnectionError, AuthenticationError


def authorized_settings(database_dir, *, key: str = "test-only-secret") -> Settings:
    from pydantic import SecretStr

    return Settings(
        environment="test",
        log_level="WARNING",
        data_dir=database_dir,
        openai_api_key=SecretStr(key),
        openai_models=["gpt-6-luna", "gpt-6.1-terra"],
        openai_model="gpt-6-luna",
    )


def chat_client(client: TestClient, database) -> TestClient:
    client.app.state.settings = authorized_settings(database.data_dir)
    return client


class SuccessfulFake:
    """Captures normalized turns and produces a complete response deterministically."""

    last_turns: Sequence[ChatTurn] = ()
    last_model = ""

    def __init__(self, _key: str, **_kwargs) -> None:
        pass

    async def stream(
        self, turns: Sequence[ChatTurn], model: str
    ) -> AsyncIterator[ChatDelta | ChatFinished]:
        SuccessfulFake.last_turns = tuple(turns)
        SuccessfulFake.last_model = model
        yield ChatDelta("Hello ")
        yield ChatDelta("from JARVIS.")
        yield ChatFinished(TokenUsage(input_tokens=17, output_tokens=8))

    async def close(self) -> None:
        return None


class InterruptedFake:
    """Emits a provisional fragment and then a normalized provider failure."""

    def __init__(self, _key: str, **_kwargs) -> None:
        pass

    async def stream(
        self, _turns: Sequence[ChatTurn], _model: str
    ) -> AsyncIterator[ChatDelta | ChatFinished]:
        yield ChatDelta("unfinished fragment")
        raise ProviderFailure("provider_unavailable", "The provider is temporarily unavailable.")

    async def close(self) -> None:
        return None


def test_context_builder_preserves_newest_turns_under_character_budget() -> None:
    turns = [ChatTurn("user", f"turn-{index}-" + "x" * 9) for index in range(8)]
    bounded = build_bounded_context(turns, max_turns=6, max_characters=50)
    assert [turn.content.split("-")[1][:1] for turn in bounded] == ["5", "6", "7"]
    assert sum(len(turn.content) for turn in bounded) <= 50


def test_model_configuration_exposes_no_secret(client: TestClient, database) -> None:
    client = chat_client(client, database)
    response = client.get("/api/v1/chat/configuration")
    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is True
    assert [model["id"] for model in body["models"]] == [
        "gemini:gemini-3.6-flash",
        "openai:gpt-6-luna",
        "openai:gpt-6.1-terra",
    ]
    assert body["default_model_id"] == "auto"
    assert body["budget_configured"] is True
    assert "test-only-secret" not in response.text
    assert "api_key" not in response.text.lower()


def test_completed_fake_chat_uses_context_and_persists_usage(
    client: TestClient, database, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.provider_runtime as provider_runtime

    client = chat_client(client, database)
    monkeypatch.setattr(provider_runtime, "OpenAIResponsesProvider", SuccessfulFake)
    conversation = client.post("/api/v1/conversations", json={"title": "Chat test"}).json()
    client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        json={"role": "user", "content": "Earlier context"},
    )

    response = client.post(
        f"/api/v1/conversations/{conversation['id']}/chat",
        json={"content": "Current question", "model_id": "openai:gpt-6.1-terra"},
    )

    assert response.status_code == 200
    assert "event: delta" in response.text
    assert "event: completed" in response.text
    assert [turn.content for turn in SuccessfulFake.last_turns] == [
        "Earlier context",
        "Current question",
    ]
    assert SuccessfulFake.last_model == "gpt-6.1-terra"
    saved = client.get(f"/api/v1/conversations/{conversation['id']}/messages").json()["items"]
    assert [message["role"] for message in saved] == ["user", "user", "assistant"]
    assistant = saved[-1]
    assert assistant["content"] == "Hello from JARVIS."
    assert assistant["model_id"] == "openai:gpt-6.1-terra"
    assert assistant["input_tokens"] == 17
    assert assistant["output_tokens"] == 8


def test_explicit_remember_command_saves_a_retrievable_preference(
    client: TestClient, database, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.provider_runtime as provider_runtime

    client = chat_client(client, database)
    monkeypatch.setattr(provider_runtime, "OpenAIResponsesProvider", SuccessfulFake)
    conversation = client.post("/api/v1/conversations", json={}).json()
    response = client.post(
        f"/api/v1/conversations/{conversation['id']}/chat",
        json={
            "content": "Please remember that I prefer short answers.",
            "model_id": "openai:gpt-6.1-terra",
        },
    )

    assert response.status_code == 200
    assert '"memory_saved": true' in response.text
    memories = client.get("/api/v1/memory?q=short").json()["items"]
    assert len(memories) == 1
    assert memories[0]["category"] == "preference"
    assert memories[0]["content"] == "I prefer short answers"


def test_chat_answers_include_retrieved_document_source_locations(
    client: TestClient, database, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.provider_runtime as provider_runtime

    client = chat_client(client, database)
    monkeypatch.setattr(provider_runtime, "OpenAIResponsesProvider", SuccessfulFake)
    upload = client.post(
        "/api/v1/knowledge/documents",
        params={"filename": "schedule.md"},
        content=b"The launch date is September 12, 2026.",
    )
    assert upload.status_code == 201
    conversation = client.post("/api/v1/conversations", json={}).json()
    response = client.post(
        f"/api/v1/conversations/{conversation['id']}/chat",
        json={
            "content": "What is the launch date in September?",
            "model_id": "openai:gpt-6.1-terra",
        },
    )
    assert response.status_code == 200
    assert "Sources:" in response.text
    assert "schedule.md, line 1-1" in response.text


def test_private_mode_keeps_exchange_out_of_persistent_messages(
    client: TestClient, database, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.provider_runtime as provider_runtime

    client = chat_client(client, database)
    monkeypatch.setattr(provider_runtime, "OpenAIResponsesProvider", SuccessfulFake)
    conversation = client.post("/api/v1/conversations", json={}).json()
    client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        json={"role": "user", "content": "Previously saved"},
    )

    response = client.post(
        f"/api/v1/conversations/{conversation['id']}/chat",
        json={
            "content": "Remember that I prefer private answers.",
            "model_id": "openai:gpt-6.1-terra",
            "private_mode": True,
        },
    )

    assert response.status_code == 200
    assert [turn.content for turn in SuccessfulFake.last_turns] == [
        "Previously saved",
        "Remember that I prefer private answers.",
    ]
    assert client.get("/api/v1/memory?q=private").json()["items"] == []
    saved = client.get(f"/api/v1/conversations/{conversation['id']}/messages").json()["items"]
    assert [item["content"] for item in saved] == ["Previously saved"]
    assert "Hello from JARVIS." in response.text


def test_chat_context_uses_only_the_latest_thirty_messages(
    client: TestClient, database, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.provider_runtime as provider_runtime

    client = chat_client(client, database)
    monkeypatch.setattr(provider_runtime, "OpenAIResponsesProvider", SuccessfulFake)
    conversation = client.post("/api/v1/conversations", json={}).json()
    for index in range(35):
        result = client.post(
            f"/api/v1/conversations/{conversation['id']}/messages",
            json={"role": "user", "content": f"context turn {index:02d}"},
        )
        assert result.status_code == 201
    client.post(
        f"/api/v1/conversations/{conversation['id']}/chat",
        json={"content": "newest prompt", "model_id": "gpt-6-luna"},
    )
    context = [turn.content for turn in SuccessfulFake.last_turns]
    assert len(context) == 30
    assert context[0] == "context turn 06"
    assert context[-1] == "newest prompt"


def test_interrupted_stream_keeps_user_turn_but_never_saves_partial_assistant(
    client: TestClient, database, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.provider_runtime as provider_runtime

    client = chat_client(client, database)
    monkeypatch.setattr(provider_runtime, "OpenAIResponsesProvider", InterruptedFake)
    conversation = client.post("/api/v1/conversations", json={}).json()
    response = client.post(
        f"/api/v1/conversations/{conversation['id']}/chat",
        json={"content": "Question that gets interrupted", "model_id": "gpt-6-luna"},
    )
    assert '"incomplete": true' in response.text
    saved = client.get(f"/api/v1/conversations/{conversation['id']}/messages").json()["items"]
    assert len(saved) == 1
    assert saved[0]["role"] == "user"


def test_missing_key_and_unknown_model_fail_safely(client: TestClient, database) -> None:
    client = TestClient(
        create_app(
            Settings(environment="test", log_level="WARNING", data_dir=database.data_dir),
            database,
        )
    )
    conversation = client.post("/api/v1/conversations", json={}).json()
    response = client.post(
        f"/api/v1/conversations/{conversation['id']}/chat",
        json={"content": "hello", "model_id": "gpt-6-luna"},
    )
    assert response.status_code == 503
    assert response.json()["code"] == "provider_not_configured"
    assert "OPENAI_API_KEY" in response.json()["message"]
    assert "test-only-secret" not in response.text

    client.app.state.settings = authorized_settings(database.data_dir)
    unsupported = client.post(
        f"/api/v1/conversations/{conversation['id']}/chat",
        json={"content": "hello", "model_id": "not-allowed"},
    )
    assert unsupported.status_code == 422
    assert unsupported.json()["code"] == "model_not_available"


def test_chat_request_rejects_credential_like_content(client: TestClient, database) -> None:
    client = chat_client(client, database)
    conversation = client.post("/api/v1/conversations", json={}).json()
    response = client.post(
        f"/api/v1/conversations/{conversation['id']}/chat",
        json={"content": "api_key=top-secret-value", "model_id": "gpt-6-luna"},
    )
    assert response.status_code == 422
    assert "top-secret-value" not in response.text


class RetryableFakeSDK:
    """Simulates one failed connection establishment followed by a short stream."""

    calls = 0

    def __init__(self, **_kwargs) -> None:
        self.responses = SimpleNamespace(create=self.create)

    async def create(self, **_kwargs):
        RetryableFakeSDK.calls += 1
        if RetryableFakeSDK.calls == 1:
            request = httpx2.Request("POST", "https://provider.invalid/v1/responses")
            raise APIConnectionError(request=request)
        return FakeEventStream()

    async def close(self) -> None:
        return None


class FakeEventStream:
    def __aiter__(self):
        self.events = iter(
            [
                SimpleNamespace(type="response.output_text.delta", delta="done"),
                SimpleNamespace(
                    type="response.completed",
                    response=SimpleNamespace(
                        usage=SimpleNamespace(input_tokens=3, output_tokens=1)
                    ),
                ),
            ]
        )
        return self

    async def __anext__(self):
        try:
            return next(self.events)
        except StopIteration:
            raise StopAsyncIteration from None


def test_provider_retries_connection_before_first_delta_and_normalizes_usage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.chat as chat_module

    RetryableFakeSDK.calls = 0
    monkeypatch.setattr(chat_module, "AsyncOpenAI", RetryableFakeSDK)
    provider = OpenAIResponsesProvider("not-a-real-key")

    async def collect():
        items = [item async for item in provider.stream([ChatTurn("user", "hello")], "gpt-6-luna")]
        await provider.close()
        return items

    items = asyncio.run(collect())
    assert RetryableFakeSDK.calls == 2
    assert items == [ChatDelta("done"), ChatFinished(TokenUsage(3, 1))]


def test_provider_does_not_retry_after_emitting_a_partial_delta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.chat as chat_module

    class PartialStream:
        def __init__(self) -> None:
            self.index = 0

        def __aiter__(self):
            return self

        async def __anext__(self):
            if self.index == 0:
                self.index += 1
                return SimpleNamespace(type="response.output_text.delta", delta="partial")
            request = httpx2.Request("POST", "https://provider.invalid/v1/responses")
            raise APIConnectionError(request=request)

    class PartialSDK:
        calls = 0

        def __init__(self, **_kwargs) -> None:
            self.responses = SimpleNamespace(create=self.create)

        async def create(self, **_kwargs):
            PartialSDK.calls += 1
            return PartialStream()

        async def close(self) -> None:
            return None

    monkeypatch.setattr(chat_module, "AsyncOpenAI", PartialSDK)
    provider = OpenAIResponsesProvider("not-a-real-key")

    async def consume():
        deltas: list[ChatDelta] = []
        with pytest.raises(ProviderFailure) as raised_error:
            async for item in provider.stream([ChatTurn("user", "hello")], "gpt-6-luna"):
                if isinstance(item, ChatDelta):
                    deltas.append(item)
        await provider.close()
        return deltas, raised_error.value

    deltas, error = asyncio.run(consume())
    assert deltas == [ChatDelta("partial")]
    assert error.code == "provider_unavailable"
    assert PartialSDK.calls == 1


def test_authentication_failure_is_normalized_without_provider_details(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.chat as chat_module

    request = httpx2.Request("POST", "https://provider.invalid/v1/responses")
    response = httpx2.Response(401, request=request)
    auth_error = AuthenticationError(
        "invalid key test-only-secret", response=response, body={"message": "invalid"}
    )

    class AuthFailureSDK:
        def __init__(self, **_kwargs) -> None:
            self.responses = SimpleNamespace(create=self.create)

        async def create(self, **_kwargs):
            raise auth_error

        async def close(self) -> None:
            return None

    monkeypatch.setattr(chat_module, "AsyncOpenAI", AuthFailureSDK)
    provider = OpenAIResponsesProvider("not-a-real-key")

    async def consume():
        with pytest.raises(ProviderFailure) as raised_error:
            _ = [item async for item in provider.stream([ChatTurn("user", "hello")], "gpt-6-luna")]
        await provider.close()
        return raised_error.value

    raised = asyncio.run(consume())
    assert raised.code == "provider_authentication"
    assert "test-only-secret" not in raised.message


def test_provider_stream_propagates_cancellation_without_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.chat as chat_module

    started = asyncio.Event()

    class SlowSDK:
        def __init__(self, **_kwargs) -> None:
            self.responses = SimpleNamespace(create=self.create)

        async def create(self, **_kwargs):
            return self

        def __aiter__(self):
            return self

        async def __anext__(self):
            started.set()
            await asyncio.Future()

        async def close(self) -> None:
            return None

    monkeypatch.setattr(chat_module, "AsyncOpenAI", SlowSDK)
    provider = OpenAIResponsesProvider("not-a-real-key")

    async def exercise() -> None:
        async def consume() -> None:
            async for _ in provider.stream([ChatTurn("user", "hello")], "gpt-6-luna"):
                pass

        task = asyncio.create_task(consume())
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await provider.close()

    asyncio.run(exercise())
