"""Local model catalog, pricing, budget and usage dashboard APIs."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.costs import (
    ModelChoice,
    active_price,
    budget_snapshot,
    usage_dashboard,
    usd_to_micros,
    utc_now,
)
from app.models import ModelPrice, ModelProfile, UsagePolicy

router = APIRouter(prefix="/api/v1/usage", tags=["usage"])
ROLES = {"simple", "general", "complex", "planning"}
CAPABILITIES = {"text", "streaming", "tools", "structured_outputs", "responses", "chat_completions"}


class UsagePolicyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    daily_limit_usd: Decimal | None = Field(
        default=None, ge=0, le=10000, max_digits=12, decimal_places=6
    )
    monthly_limit_usd: Decimal | None = Field(
        default=None, ge=0, le=10000, max_digits=12, decimal_places=6
    )
    task_limit_usd: Decimal | None = Field(
        default=None, ge=0, le=10000, max_digits=12, decimal_places=6
    )
    max_output_tokens: int | None = Field(default=None, ge=128, le=8192)
    max_model_calls_per_task: int | None = Field(default=None, ge=1, le=100)
    warning_thresholds: list[int] | None = Field(default=None, min_length=1, max_length=5)
    role_models: dict[str, str] | None = None
    fallback_enabled: bool | None = None
    fallback_models: dict[str, str] | None = None
    complexity_threshold: int | None = Field(default=None, ge=100, le=20_000)

    @model_validator(mode="after")
    def validate_policy(self) -> UsagePolicyUpdate:
        for mapping in (self.role_models, self.fallback_models):
            if mapping is not None and (
                set(mapping) - ROLES
                or any(not value or len(value) > 160 for value in mapping.values())
            ):
                raise ValueError("Routing maps must use supported logical roles and model IDs.")
        if self.warning_thresholds is not None:
            if any(value < 1 or value > 99 for value in self.warning_thresholds):
                raise ValueError("Budget warning thresholds must be between 1 and 99 percent.")
            if sorted(set(self.warning_thresholds)) != self.warning_thresholds:
                raise ValueError("Budget warning thresholds must be unique and increasing.")
        if not self.model_fields_set:
            raise ValueError("At least one budget or routing setting is required.")
        return self


class ModelProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    roles: list[Literal["simple", "general", "complex", "planning"]] | None = Field(
        default=None, max_length=4
    )
    capabilities: (
        list[
            Literal[
                "text", "streaming", "tools", "structured_outputs", "responses", "chat_completions"
            ]
        ]
        | None
    ) = Field(default=None, min_length=1, max_length=6)
    privacy_class: str | None = Field(default=None, min_length=3, max_length=80)
    privacy_notice: str | None = Field(default=None, min_length=10, max_length=400)
    max_context_tokens: int | None = Field(default=None, ge=1024, le=2_000_000)
    max_output_tokens: int | None = Field(default=None, ge=128, le=128_000)

    @model_validator(mode="after")
    def require_update(self) -> ModelProfileUpdate:
        if not self.model_fields_set:
            raise ValueError("At least one model capability field is required.")
        return self


class PricingUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input_usd_per_million: Decimal = Field(ge=0, le=100_000, max_digits=18, decimal_places=9)
    output_usd_per_million: Decimal = Field(ge=0, le=100_000, max_digits=18, decimal_places=9)
    cached_input_usd_per_million: Decimal = Field(
        default=Decimal(0), ge=0, le=100_000, max_digits=18, decimal_places=9
    )
    minimum_charge_usd: Decimal = Field(
        default=Decimal(0), ge=0, le=1000, max_digits=12, decimal_places=6
    )
    source_url: HttpUrl
    effective_from: datetime
    effective_until: datetime | None = None

    @model_validator(mode="after")
    def validate_effective_range(self) -> PricingUpdate:
        if self.effective_until and self.effective_until <= self.effective_from:
            raise ValueError("Pricing end time must be after its effective start.")
        return self


class PricingRead(BaseModel):
    id: str
    provider: str
    model_id: str
    billing_unit: str
    input_usd_per_million: str
    output_usd_per_million: str
    cached_input_usd_per_million: str
    minimum_charge_usd: str
    currency: str
    source_url: str
    effective_from: datetime
    effective_until: datetime | None
    recorded_at: datetime
    active: bool


def _request(request: Request):
    return request.app.state


def _allowed_pricing_source(provider: str, source_url: HttpUrl) -> bool:
    parsed = urlsplit(str(source_url))
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    trusted_hosts = {
        "openai": {"developers.openai.com", "platform.openai.com"},
        "gemini": {"ai.google.dev", "aistudio.google.com"},
    }
    return host in trusted_hosts.get(provider, set())


def _profile_response(profile: ModelProfile, settings, session: Session) -> dict[str, object]:
    choice = ModelChoice(
        provider=profile.provider,
        model_id=profile.model_id,
        label=profile.label,
        roles=tuple(json.loads(profile.roles_json)),
        capabilities=frozenset(json.loads(profile.capabilities_json)),
        privacy_class=profile.privacy_class,
        privacy_notice=profile.privacy_notice,
        max_context_tokens=profile.max_context_tokens,
        max_output_tokens=profile.max_output_tokens,
        configured=(
            bool(settings.openai_api_key and settings.openai_api_key.get_secret_value())
            if profile.provider == "openai"
            else bool(
                settings.gemini_api_key
                and settings.gemini_api_key.get_secret_value()
                and settings.gemini_paid_billing_confirmed
            )
        ),
        enabled=profile.enabled,
        qualified_id=f"{profile.provider}:{profile.model_id}",
    )
    try:
        price = active_price(session, choice)
        price_read = {
            "input_usd_per_million": str(price.input_usd_per_million),
            "output_usd_per_million": str(price.output_usd_per_million),
            "cached_input_usd_per_million": str(price.cached_input_usd_per_million),
            "source_url": price.source_url,
            "effective_from": price.effective_from,
            "effective_until": price.effective_until,
            "recorded_at": price.recorded_at,
        }
    except Exception:
        price_read = None
    return {
        "id": choice.qualified_id,
        "provider": profile.provider,
        "model_id": profile.model_id,
        "label": profile.label,
        "roles": list(choice.roles),
        "capabilities": sorted(choice.capabilities),
        "privacy_class": choice.privacy_class,
        "privacy_notice": choice.privacy_notice,
        "max_context_tokens": choice.max_context_tokens,
        "max_output_tokens": choice.max_output_tokens,
        "enabled": choice.enabled,
        "configured": choice.configured,
        "price": price_read,
    }


@router.get("/dashboard")
def get_usage_dashboard(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, object]:
    session = _request(request).database.session_factory()
    try:
        return usage_dashboard(session, limit=limit)
    finally:
        session.close()


@router.get("/policy")
def get_usage_policy(request: Request) -> dict[str, object]:
    session = _request(request).database.session_factory()
    try:
        return budget_snapshot(session)
    finally:
        session.close()


@router.patch("/policy")
def update_usage_policy(payload: UsagePolicyUpdate, request: Request) -> dict[str, object]:
    database = _request(request).database
    session = database.session_factory()
    try:
        policy = session.get(UsagePolicy, 1)
        if policy is None:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "usage_unavailable",
                    "message": "Usage settings are not initialized.",
                },
            )
        values = payload.model_dump(exclude_unset=True)
        for field, column in (
            ("daily_limit_usd", "daily_limit_micros"),
            ("monthly_limit_usd", "monthly_limit_micros"),
            ("task_limit_usd", "task_limit_micros"),
        ):
            if field in values:
                setattr(policy, column, usd_to_micros(values.pop(field)))
        if "warning_thresholds" in values:
            policy.warning_thresholds_json = json.dumps(values.pop("warning_thresholds"))
        if "role_models" in values:
            policy.role_models_json = json.dumps(values.pop("role_models"))
        if "fallback_models" in values:
            policy.fallback_models_json = json.dumps(values.pop("fallback_models"))
        for name, value in values.items():
            setattr(policy, name, value)
        if policy.daily_limit_micros > policy.monthly_limit_micros > 0:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "invalid_budget",
                    "message": "Daily budget cannot exceed the monthly budget.",
                },
            )
        if policy.task_limit_micros > policy.monthly_limit_micros > 0:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "invalid_budget",
                    "message": "Per-task budget cannot exceed the monthly budget.",
                },
            )
        policy.revision += 1
        policy.updated_at = utc_now()
        session.commit()
        return budget_snapshot(session)
    except HTTPException:
        session.rollback()
        raise
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@router.get("/models")
def get_models(request: Request) -> dict[str, object]:
    state = _request(request)
    session = state.database.session_factory()
    try:
        allowed = {
            *(("openai", model) for model in state.settings.openai_models),
            *(("gemini", model) for model in state.settings.gemini_models),
        }
        profiles = list(
            session.scalars(
                select(ModelProfile).order_by(ModelProfile.provider, ModelProfile.model_id)
            )
        )
        models = [
            _profile_response(profile, state.settings, session)
            for profile in profiles
            if (profile.provider, profile.model_id) in allowed
        ]
        future_prices = list(
            session.scalars(
                select(ModelPrice)
                .where(ModelPrice.effective_from > utc_now())
                .order_by(ModelPrice.provider, ModelPrice.model_id, ModelPrice.effective_from)
            )
        )
        return {
            "roles": sorted(ROLES),
            "items": models,
            "future_prices": [
                {
                    "provider": price.provider,
                    "model_id": price.model_id,
                    "input_usd_per_million": str(price.input_usd_per_million),
                    "output_usd_per_million": str(price.output_usd_per_million),
                    "effective_from": price.effective_from,
                    "source_url": price.source_url,
                }
                for price in future_prices
                if (price.provider, price.model_id) in allowed
            ],
            "policy": budget_snapshot(session).get("limits", {}),
        }
    finally:
        session.close()


@router.patch("/models/{provider}/{model_id}")
def update_model_profile(
    provider: str,
    model_id: str,
    payload: ModelProfileUpdate,
    request: Request,
) -> dict[str, object]:
    state = _request(request)
    session = state.database.session_factory()
    try:
        profile = session.scalar(
            select(ModelProfile).where(
                ModelProfile.provider == provider,
                ModelProfile.model_id == model_id,
            )
        )
        if profile is None:
            raise HTTPException(
                status_code=404,
                detail={"code": "model_not_found", "message": "Model profile not found."},
            )
        values = payload.model_dump(exclude_unset=True)
        for key, target in (("roles", "roles_json"), ("capabilities", "capabilities_json")):
            if key in values:
                setattr(profile, target, json.dumps(values.pop(key)))
        for key, value in values.items():
            setattr(profile, key, value)
        profile.updated_at = utc_now()
        session.commit()
        return _profile_response(profile, state.settings, session)
    finally:
        session.close()


@router.get("/pricing")
def get_pricing(request: Request) -> dict[str, object]:
    session = _request(request).database.session_factory()
    try:
        now = utc_now()
        rows = list(
            session.scalars(
                select(ModelPrice).order_by(
                    ModelPrice.provider, ModelPrice.model_id, ModelPrice.effective_from.desc()
                )
            )
        )
        return {
            "items": [
                PricingRead(
                    id=item.id,
                    provider=item.provider,
                    model_id=item.model_id,
                    billing_unit=item.billing_unit,
                    input_usd_per_million=str(item.input_usd_per_million),
                    output_usd_per_million=str(item.output_usd_per_million),
                    cached_input_usd_per_million=str(item.cached_input_usd_per_million),
                    minimum_charge_usd=f"{Decimal(item.minimum_charge_micros) / 1_000_000:.6f}",
                    currency=item.currency,
                    source_url=item.source_url,
                    effective_from=item.effective_from,
                    effective_until=item.effective_until,
                    recorded_at=item.recorded_at,
                    active=item.effective_from <= now
                    and (item.effective_until is None or item.effective_until > now),
                ).model_dump()
                for item in rows
            ]
        }
    finally:
        session.close()


@router.put("/pricing/{provider}/{model_id}")
def add_pricing(
    provider: str,
    model_id: str,
    payload: PricingUpdate,
    request: Request,
) -> dict[str, object]:
    if not _allowed_pricing_source(provider, payload.source_url):
        raise HTTPException(
            status_code=422,
            detail={
                "code": "unapproved_pricing_source",
                "message": "Pricing sources must use the provider's official documentation host.",
            },
        )
    session = _request(request).database.session_factory()
    try:
        profile = session.scalar(
            select(ModelProfile).where(
                ModelProfile.provider == provider,
                ModelProfile.model_id == model_id,
            )
        )
        if profile is None:
            raise HTTPException(
                status_code=404,
                detail={"code": "model_not_found", "message": "Model profile not found."},
            )
        start = (
            payload.effective_from.astimezone(UTC)
            if payload.effective_from.tzinfo
            else payload.effective_from.replace(tzinfo=UTC)
        )
        end = (
            payload.effective_until.astimezone(UTC)
            if payload.effective_until and payload.effective_until.tzinfo
            else payload.effective_until
        )
        if end and end.tzinfo is None:
            end = end.replace(tzinfo=UTC)
        price = ModelPrice(
            id=str(uuid4()),
            provider=provider,
            model_id=model_id,
            billing_unit="tokens",
            input_usd_per_million=payload.input_usd_per_million,
            output_usd_per_million=payload.output_usd_per_million,
            cached_input_usd_per_million=payload.cached_input_usd_per_million,
            minimum_charge_micros=usd_to_micros(payload.minimum_charge_usd),
            additional_charges_json="{}",
            currency="USD",
            source_url=str(payload.source_url),
            effective_from=start,
            effective_until=end,
            recorded_at=utc_now(),
            created_at=utc_now(),
        )
        session.add(price)
        session.commit()
        return {
            "id": price.id,
            "provider": provider,
            "model_id": model_id,
            "effective_from": price.effective_from.isoformat(),
            "source_url": price.source_url,
        }
    finally:
        session.close()
