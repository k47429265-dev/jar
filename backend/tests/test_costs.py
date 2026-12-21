"""Budget reservation and local usage API regression coverage; providers are never called."""

from __future__ import annotations

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from app.chat import ChatDelta, ChatFinished, ChatTurn, ProviderFailure, TokenUsage
from app.config import Settings
from app.costs import (
    CostManager,
    Reservation,
    UsageScope,
    calculate_cost_micros,
    ensure_cost_catalog,
    resolve_model,
)
from app.database import Database
from app.models import AgentTask, UsagePolicy, UsageRecord
from app.provider_runtime import MeteredProvider, ProviderRegistry
from fastapi.testclient import TestClient
from pydantic import SecretStr


def test_cost_rounding_and_catalog_requires_configured_provider(database: Database) -> None:
    database.migrate()
    settings = Settings(environment="test", data_dir=database.data_dir)
    ensure_cost_catalog(database, settings)
    with database.session_factory() as session:
        with pytest.raises(ProviderFailure) as error:
            resolve_model(session, settings, "auto", role="chat", complexity_text="hi")
    assert error.value.code == "provider_not_configured"
    assert calculate_cost_micros(1, 1, Decimal("0.1"), Decimal("0.5")) == 1


def _configured_cost_manager(database: Database) -> tuple[Settings, CostManager]:
    database.migrate()
    settings = Settings(
        environment="test",
        data_dir=database.data_dir,
        openai_api_key=SecretStr("controlled-test-key"),
    )
    ensure_cost_catalog(database, settings)
    return settings, CostManager(database)


def test_auto_routing_uses_economical_simple_and_complex_roles(database: Database) -> None:
    settings, _ = _configured_cost_manager(database)
    with database.session_factory() as session:
        simple = resolve_model(session, settings, "auto", role="chat", complexity_text="hi")
        complex_request = resolve_model(
            session,
            settings,
            "auto",
            role="chat",
            complexity_text=(
                "Please debug this entire codebase and compare the architecture step by step."
            ),
        )
    assert simple.qualified_id == "openai:gpt-6-luna"
    assert complex_request.qualified_id == "openai:gpt-6.1-terra"


def test_reservation_rejects_output_budget_beyond_context_limit(database: Database) -> None:
    settings, manager = _configured_cost_manager(database)
    with database.session_factory() as session:
        choice = resolve_model(session, settings, "openai:gpt-6-luna", role="simple")
    constrained_choice = replace(choice, max_context_tokens=1_500)

    with pytest.raises(ProviderFailure) as error:
        manager.reserve(
            constrained_choice,
            UsageScope(scope_id="context-limit-test", operation="chat"),
            [{"role": "user", "content": "hello"}],
            [],
        )
    assert error.value.code == "model_context_exceeded"
    with database.session_factory() as session:
        assert session.query(UsageRecord).count() == 0


def test_invalid_tool_response_keeps_reservation_uncertain(database: Database) -> None:
    settings, manager = _configured_cost_manager(database)
    with database.session_factory() as session:
        choice = resolve_model(session, settings, "openai:gpt-6-luna", role="simple")
    reservation = manager.reserve(
        choice,
        UsageScope(scope_id="malformed-response", operation="chat"),
        [{"role": "user", "content": "hello"}],
        [],
    )

    manager.settle(
        reservation,
        None,
        started_at=datetime.now(UTC),
        error_code="invalid_tool_call",
    )
    with database.session_factory() as session:
        record = session.get(UsageRecord, reservation.id)
    assert record is not None
    assert record.status == "uncertain"
    assert record.reserved_micros == reservation.reserved_micros


def test_reservations_block_over_budget_and_settlement_remains_an_estimate(
    database: Database,
) -> None:
    settings, manager = _configured_cost_manager(database)
    with database.session_factory() as session:
        choice = resolve_model(session, settings, "openai:gpt-6-luna", role="simple")
    task_id = str(uuid4())
    now = datetime.now(UTC)
    with database.session_factory.begin() as session:
        session.add(
            AgentTask(
                id=task_id,
                request_text="test task",
                model_id=choice.qualified_id,
                status="queued",
                created_at=now,
                updated_at=now,
            )
        )
    scope = UsageScope(
        scope_id=task_id,
        operation="task_planning",
        task_id=task_id,
    )

    reservation = manager.reserve(choice, scope, [{"role": "user", "content": "hello"}], [])
    assert reservation.reserved_micros > 0
    with database.session_factory.begin() as session:
        policy = session.get(UsagePolicy, 1)
        assert policy is not None
        policy.task_limit_micros = reservation.reserved_micros
    with pytest.raises(ProviderFailure) as error:
        manager.reserve(choice, scope, [{"role": "user", "content": "hello"}], [])
    assert error.value.code == "budget_exhausted"

    manager.settle(
        reservation,
        TokenUsage(input_tokens=12, output_tokens=3),
        started_at=datetime.now(UTC),
    )
    with database.session_factory() as session:
        from app.costs import usage_dashboard

        result = usage_dashboard(session)
    settled = next(item for item in result["recent"] if item["status"] == "settled")
    assert settled["confirmed_usd"] is None
    assert settled["estimated_usd"] != "0.000000"
    assert settled["task_id"] == task_id
    assert result["most_expensive_tasks"][0]["scope_id"] == task_id[:12]


def test_concurrent_reservations_serialize_against_one_task_budget(database: Database) -> None:
    settings, manager = _configured_cost_manager(database)
    with database.session_factory() as session:
        choice = resolve_model(session, settings, "openai:gpt-6-luna", role="simple")
    scope = UsageScope(scope_id="concurrent-scope", operation="chat")
    one_call = manager.reserve(choice, scope, [{"role": "user", "content": "hello"}], [])
    manager.settle(
        one_call,
        TokenUsage(input_tokens=12, output_tokens=3),
        started_at=datetime.now(UTC),
    )
    with database.session_factory.begin() as session:
        policy = session.get(UsagePolicy, 1)
        assert policy is not None
        # Covers the settled charge plus one reservation, but not two simultaneous reservations.
        policy.task_limit_micros = one_call.reserved_micros + 100

    def reserve_once() -> Reservation | str:
        try:
            return manager.reserve(choice, scope, [{"role": "user", "content": "hello"}], [])
        except ProviderFailure as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: reserve_once(), range(2)))
    assert sum(isinstance(result, Reservation) for result in results) == 1
    assert results.count("budget_exhausted") == 1


class _FakeStreamProvider:
    def __init__(self, items: list[object]) -> None:
        self.items = items

    async def stream(self, turns: object, model: str):
        del turns, model
        for item in self.items:
            if isinstance(item, BaseException):
                raise item
            yield item

    async def close(self) -> None:
        return None


def test_fallback_runs_only_before_output_and_is_metered(database: Database) -> None:
    database.migrate()
    settings = Settings(
        environment="test",
        data_dir=database.data_dir,
        openai_api_key=SecretStr("controlled-test-key"),
    )
    ensure_cost_catalog(database, settings)
    with database.session_factory.begin() as session:
        policy = session.get(UsagePolicy, 1)
        assert policy is not None
        policy.fallback_enabled = True
        policy.fallback_models_json = json.dumps({"general": "openai:gpt-6.1-terra"})
    registry = ProviderRegistry(database, settings)
    provider = registry.create(
        "openai:gpt-6-luna",
        role="general",
        complexity_text="x" * 200,
        scope=UsageScope(scope_id="fallback-allowed", operation="chat"),
    )
    assert provider.fallback is not None
    provider.raw = _FakeStreamProvider(
        [ProviderFailure("provider_unavailable", "controlled outage")]
    )
    provider.fallback.raw = _FakeStreamProvider(
        [ChatDelta("fallback answer"), ChatFinished(TokenUsage(input_tokens=10, output_tokens=3))]
    )
    turns = [ChatTurn(role="user", content="long enough to route to general")]
    received = asyncio.run(_collect_stream(provider, turns))
    assert any(isinstance(item, ChatDelta) and item.text == "fallback answer" for item in received)
    assert provider.used_choice.model_id == "gpt-6.1-terra"
    asyncio.run(provider.close())

    after_output = registry.create(
        "openai:gpt-6-luna",
        role="general",
        complexity_text="x" * 200,
        scope=UsageScope(scope_id="fallback-after-output", operation="chat"),
    )
    after_output.raw = _FakeStreamProvider(
        [ChatDelta("partial text"), ProviderFailure("provider_unavailable", "controlled outage")]
    )
    after_output.fallback.raw = _FakeStreamProvider([ChatDelta("must not run")])
    with pytest.raises(ProviderFailure):
        asyncio.run(_collect_stream(after_output, turns))
    assert after_output.used_choice.model_id == "gpt-6-luna"
    asyncio.run(after_output.close())


async def _collect_stream(provider: MeteredProvider, turns: list[ChatTurn]) -> list[object]:
    return [item async for item in provider.stream(turns, "ignored")]


def test_fallback_with_different_privacy_class_is_not_authorized(database: Database) -> None:
    database.migrate()
    settings = Settings(
        environment="test",
        data_dir=database.data_dir,
        openai_api_key=SecretStr("controlled-openai-key"),
        gemini_api_key=SecretStr("controlled-gemini-key"),
        gemini_paid_billing_confirmed=True,
    )
    ensure_cost_catalog(database, settings)
    with database.session_factory.begin() as session:
        policy = session.get(UsagePolicy, 1)
        assert policy is not None
        policy.fallback_enabled = True
        policy.fallback_models_json = json.dumps({"general": "gemini:gemini-3.6-flash"})
    provider = ProviderRegistry(database, settings).create(
        "openai:gpt-6-luna",
        role="general",
        complexity_text="x" * 200,
        scope=UsageScope(scope_id="fallback-scope", operation="chat"),
    )
    try:
        assert provider.fallback is None
    finally:
        asyncio.run(provider.close())


def test_usage_api_policy_and_catalog_are_local_and_validate_limits(client: TestClient) -> None:
    response = client.get("/api/v1/usage/dashboard")
    assert response.status_code == 200
    assert response.json()["configured"] is True  # test fixture seeds bounded local limits

    catalog = client.get("/api/v1/usage/models")
    assert catalog.status_code == 200
    assert catalog.json()["items"]
    assert all(not model["configured"] for model in catalog.json()["items"])
    profiles = {model["id"]: model for model in catalog.json()["items"]}
    assert profiles["openai:gpt-6-luna"]["max_context_tokens"] == 1_050_000
    assert profiles["openai:gpt-6.1-terra"]["max_context_tokens"] == 1_050_000
    assert profiles["gemini:gemini-3.6-flash"]["max_context_tokens"] == 1_048_576
    assert Decimal(
        profiles["gemini:gemini-3.6-flash"]["price"]["input_usd_per_million"]
    ) == Decimal("0.75")
    assert profiles["gemini:gemini-3.6-flash"]["price"]["effective_until"] == "2027-01-01T00:00:00Z"

    invalid = client.patch(
        "/api/v1/usage/policy",
        json={"daily_limit_usd": "20", "monthly_limit_usd": "10"},
    )
    assert invalid.status_code == 422

    saved = client.patch(
        "/api/v1/usage/policy",
        json={
            "daily_limit_usd": "5",
            "monthly_limit_usd": "50",
            "task_limit_usd": "4",
            "max_output_tokens": 1024,
            "role_models": {"simple": "openai:gpt-6-luna"},
        },
    )
    assert saved.status_code == 200
    assert saved.json()["configured"] is True
    assert saved.json()["limits"]["daily_usd"] == "5.000000"
    assert client.get("/api/v1/usage/dashboard").json()["limits"]["max_output_tokens"] == 1024


def test_pricing_api_accepts_only_provider_docs_hosts_and_calls_entries_recorded(
    client: TestClient,
) -> None:
    payload = {
        "input_usd_per_million": "0.2",
        "output_usd_per_million": "0.8",
        "cached_input_usd_per_million": "0.02",
        "source_url": "https://example.net/pricing",
        "effective_from": "2026-12-20T00:00:00Z",
    }
    rejected = client.put("/api/v1/usage/pricing/openai/gpt-6-luna", json=payload)
    assert rejected.status_code == 422
    payload["source_url"] = "http://developers.openai.com/api/docs/pricing"
    insecure = client.put("/api/v1/usage/pricing/openai/gpt-6-luna", json=payload)
    assert insecure.status_code == 422
    payload["source_url"] = "https://developers.openai.com/api/docs/pricing"
    accepted = client.put("/api/v1/usage/pricing/openai/gpt-6-luna", json=payload)
    assert accepted.status_code == 200
    model = next(
        item
        for item in client.get("/api/v1/usage/models").json()["items"]
        if item["id"] == "openai:gpt-6-luna"
    )
    assert "recorded_at" in model["price"]
    assert "verified_at" not in model["price"]


def test_usage_policy_rejects_unknown_routing_roles(client: TestClient) -> None:
    response = client.patch(
        "/api/v1/usage/policy",
        json={"role_models": {"unrestricted": "openai:gpt-6-luna"}},
    )
    assert response.status_code == 422
