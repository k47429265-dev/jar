"""Dated pricing, atomic local budget reservations, and sanitized usage reporting."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, time
from decimal import ROUND_CEILING, Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session

from app.chat import ProviderFailure, TokenUsage
from app.config import Settings
from app.database import Database
from app.models import ModelPrice, ModelProfile, UsagePolicy, UsageRecord

logger = logging.getLogger("jarvis.costs")
MICROS_PER_USD = 1_000_000
PRICE_INPUT_OPENAI = "https://developers.openai.com/api/docs/pricing"
PRICE_TERRA_OPENAI = "https://developers.openai.com/api/docs/models/gpt-6.1-terra"
PRICE_GEMINI = "https://aistudio.google.com/docs/models/gemini-3.6-flash"
GEMINI_NOTICE = (
    "Paid Gemini API only: Google states unpaid-service prompts may be used to improve "
    "products and reviewed by humans. Do not route private data through unpaid service."
)
OPENAI_NOTICE = (
    "OpenAI API data is not used for training by default; abuse monitoring and retention "
    "may apply. Review current provider terms before sending sensitive content."
)


@dataclass(frozen=True)
class ModelChoice:
    """A configured provider/model and its local, non-secret metadata."""

    provider: str
    model_id: str
    label: str
    roles: tuple[str, ...]
    capabilities: frozenset[str]
    privacy_class: str
    privacy_notice: str
    max_context_tokens: int
    max_output_tokens: int
    configured: bool
    enabled: bool
    qualified_id: str


@dataclass(frozen=True)
class Reservation:
    """Persisted spend reservation preceding one provider operation."""

    id: str
    provider: str
    model_id: str
    max_output_tokens: int
    reserved_micros: int


@dataclass(frozen=True)
class UsageScope:
    """The user/task boundary against which a sequence of model calls is budgeted."""

    scope_id: str
    operation: str
    task_id: str | None = None
    conversation_id: str | None = None


def utc_now() -> datetime:
    return datetime.now(UTC)


def usd_to_micros(value: Decimal | float | int) -> int:
    """Convert USD to non-negative integer micro-dollars, rounding up safely."""
    amount = Decimal(str(value))
    if not amount.is_finite() or amount < 0:
        raise ValueError("USD amounts must be finite and non-negative")
    return int((amount * MICROS_PER_USD).quantize(Decimal("1"), rounding=ROUND_CEILING))


def micros_to_usd(value: int) -> str:
    return f"{Decimal(value) / MICROS_PER_USD:.6f}"


def calculate_cost_micros(
    input_tokens: int,
    output_tokens: int,
    input_rate: Decimal,
    output_rate: Decimal,
    cached_input_tokens: int = 0,
    cached_rate: Decimal = Decimal(0),
) -> int:
    """Estimate USD/token charges from rates per million tokens; never round down."""
    if min(input_tokens, output_tokens, cached_input_tokens) < 0:
        raise ValueError("Token counts cannot be negative")
    cached = min(input_tokens, cached_input_tokens)
    uncached = input_tokens - cached
    micros = (
        Decimal(uncached) * input_rate
        + Decimal(cached) * cached_rate
        + Decimal(output_tokens) * output_rate
    )
    return int(micros.quantize(Decimal("1"), rounding=ROUND_CEILING))


def request_token_upper_bound(input_items: Any, tools: Any) -> int:
    """Bound text/JSON request units conservatively using UTF-8 bytes plus fixed overhead."""
    serialized = json.dumps(
        {"input": input_items, "tools": tools}, ensure_ascii=False, separators=(",", ":")
    )
    return len(serialized.encode("utf-8")) + 4096


def _configured(settings: Settings, provider: str) -> bool:
    if provider == "openai":
        return bool(settings.openai_api_key and settings.openai_api_key.get_secret_value())
    if provider == "gemini":
        return bool(
            settings.gemini_api_key
            and settings.gemini_api_key.get_secret_value()
            and settings.gemini_paid_billing_confirmed
        )
    return False


def _default_profile(provider: str, model_id: str, now: datetime) -> ModelProfile:
    if provider == "openai" and model_id == "gpt-6-luna":
        roles = ["simple", "general", "planning"]
        capabilities = ["text", "streaming", "tools", "structured_outputs", "responses"]
        privacy_class, notice, context, output = (
            "api_no_training_default",
            OPENAI_NOTICE,
            1_050_000,
            4096,
        )
        label = "GPT-6 Luna · economical"
    elif provider == "openai" and model_id == "gpt-6.1-terra":
        roles = ["general", "complex", "planning"]
        capabilities = ["text", "streaming", "tools", "structured_outputs", "responses"]
        privacy_class, notice, context, output = (
            "api_no_training_default",
            OPENAI_NOTICE,
            1_050_000,
            4096,
        )
        label = "GPT-6.1 Terra · advanced"
    elif provider == "gemini" and model_id == "gemini-3.6-flash":
        roles = ["general", "complex", "planning"]
        capabilities = ["text", "streaming", "tools", "structured_outputs", "chat_completions"]
        privacy_class, notice, context, output = (
            "paid_api_no_product_training",
            GEMINI_NOTICE,
            1_048_576,
            4096,
        )
        label = "Gemini 3.6 Flash · optional paid provider"
    else:
        roles = ["general"]
        capabilities = ["text", "streaming"]
        privacy_class = "provider_terms_unreviewed"
        notice = "Provider privacy handling has not been reviewed; do not send sensitive content."
        context, output, label = 8192, 2048, f"{provider} · {model_id}"
    return ModelProfile(
        id=str(uuid4()),
        provider=provider,
        model_id=model_id,
        label=label,
        roles_json=json.dumps(roles),
        capabilities_json=json.dumps(capabilities),
        privacy_class=privacy_class,
        privacy_notice=notice,
        max_context_tokens=context,
        max_output_tokens=output,
        enabled=True,
        created_at=now,
        updated_at=now,
    )


def ensure_cost_catalog(database: Database, settings: Settings) -> None:
    """Seed local policy/profile/pricing metadata idempotently; never overwrite user edits."""
    now = utc_now()
    profiles = [
        *(("openai", model) for model in settings.openai_models),
        *(("gemini", model) for model in settings.gemini_models),
    ]
    with database.session_factory.begin() as session:
        policy = session.get(UsagePolicy, 1)
        if policy is None:
            default_role_models = {
                "simple": "openai:gpt-6-luna",
                "general": "openai:gpt-6-luna",
                "complex": "openai:gpt-6.1-terra",
                "planning": "openai:gpt-6-luna",
            }
            session.add(
                UsagePolicy(
                    id=1,
                    daily_limit_micros=usd_to_micros(Decimal("10"))
                    if settings.environment == "test"
                    else 0,
                    monthly_limit_micros=usd_to_micros(Decimal("100"))
                    if settings.environment == "test"
                    else 0,
                    task_limit_micros=usd_to_micros(Decimal("10"))
                    if settings.environment == "test"
                    else 0,
                    max_output_tokens=2048,
                    max_model_calls_per_task=12,
                    warning_thresholds_json="[50,75,90]",
                    role_models_json=json.dumps(default_role_models),
                    fallback_enabled=False,
                    fallback_models_json="{}",
                    complexity_threshold=900,
                    revision=0,
                    updated_at=now,
                )
            )
        existing_profiles = {
            (profile.provider, profile.model_id): profile
            for profile in session.scalars(select(ModelProfile))
        }
        for provider, model_id in profiles:
            if (provider, model_id) not in existing_profiles:
                session.add(_default_profile(provider, model_id, now))
        existing_prices = {
            (price.provider, price.model_id, price.effective_from)
            for price in session.scalars(select(ModelPrice))
        }
        seeded_prices = [
            (
                "openai",
                "gpt-6-luna",
                Decimal("0.10"),
                Decimal("0.50"),
                Decimal("0.01"),
                PRICE_INPUT_OPENAI,
                datetime(2026, 12, 20, tzinfo=UTC),
                None,
            ),
            (
                "openai",
                "gpt-6.1-terra",
                Decimal("1.00"),
                Decimal("5.00"),
                Decimal("0.05"),
                PRICE_TERRA_OPENAI,
                datetime(2026, 12, 20, tzinfo=UTC),
                None,
            ),
            (
                "gemini",
                "gemini-3.6-flash",
                Decimal("0.75"),
                Decimal("3.75"),
                Decimal("0.075"),
                PRICE_GEMINI,
                datetime(2026, 12, 20, tzinfo=UTC),
                datetime(2027, 1, 1, tzinfo=UTC),
            ),
            (
                "gemini",
                "gemini-3.6-flash",
                Decimal("1.50"),
                Decimal("7.50"),
                Decimal("0.15"),
                PRICE_GEMINI,
                datetime(2027, 1, 1, tzinfo=UTC),
                None,
            ),
        ]
        for (
            provider,
            model_id,
            input_rate,
            output_rate,
            cached_rate,
            source,
            effective_from,
            effective_until,
        ) in seeded_prices:
            if (provider, model_id, effective_from) in existing_prices:
                continue
            session.add(
                ModelPrice(
                    id=str(uuid4()),
                    provider=provider,
                    model_id=model_id,
                    billing_unit="tokens",
                    input_usd_per_million=input_rate,
                    output_usd_per_million=output_rate,
                    cached_input_usd_per_million=cached_rate,
                    minimum_charge_micros=0,
                    additional_charges_json="{}",
                    currency="USD",
                    source_url=source,
                    effective_from=effective_from,
                    effective_until=effective_until,
                    recorded_at=now,
                    created_at=now,
                )
            )
        session.flush()
        session.execute(
            update(UsageRecord).where(UsageRecord.status == "reserved").values(status="uncertain")
        )


def qualified_model_id(provider: str, model_id: str) -> str:
    return f"{provider}:{model_id}"


def provider_model_id(value: str) -> tuple[str, str]:
    if ":" in value:
        provider, model_id = value.split(":", 1)
        return provider, model_id
    return "openai", value


def list_model_choices(session: Session, settings: Settings) -> list[ModelChoice]:
    allowed = {
        *(("openai", item) for item in settings.openai_models),
        *(("gemini", item) for item in settings.gemini_models),
    }
    result: list[ModelChoice] = []
    for profile in session.scalars(
        select(ModelProfile).order_by(ModelProfile.provider, ModelProfile.model_id)
    ):
        if (profile.provider, profile.model_id) not in allowed:
            continue
        result.append(
            ModelChoice(
                provider=profile.provider,
                model_id=profile.model_id,
                label=profile.label,
                roles=tuple(json.loads(profile.roles_json)),
                capabilities=frozenset(json.loads(profile.capabilities_json)),
                privacy_class=profile.privacy_class,
                privacy_notice=profile.privacy_notice,
                max_context_tokens=profile.max_context_tokens,
                max_output_tokens=profile.max_output_tokens,
                configured=_configured(settings, profile.provider),
                enabled=profile.enabled,
                qualified_id=qualified_model_id(profile.provider, profile.model_id),
            )
        )
    return result


def effective_role(role: str, complexity_text: str, complexity_threshold: int) -> str:
    """Map generic chat roles to deterministic logical complexity roles."""
    actual_role = role
    if role in {"general", "chat"}:
        lowered = complexity_text.casefold()
        complex_markers = (
            "step by step",
            "multi-step",
            "multiple steps",
            "plan and",
            "analyze",
            "architecture",
            "debug",
            "codebase",
            "build an app",
            "compare",
        )
        if len(complexity_text) > complexity_threshold or any(
            marker in lowered for marker in complex_markers
        ):
            actual_role = "complex"
        elif role in {"general", "chat"} and len(complexity_text) <= 180:
            actual_role = "simple"
        elif role == "chat":
            actual_role = "general"
    return actual_role


def resolve_model(
    session: Session,
    settings: Settings,
    requested_id: str,
    *,
    role: str,
    complexity_text: str = "",
    require_tools: bool = False,
) -> ModelChoice:
    """Resolve an explicit override or deterministic logical model role."""
    profiles = list_model_choices(session, settings)
    policy = session.get(UsagePolicy, 1)
    if policy is None:
        raise ProviderFailure("budget_not_configured", "Local cost settings are not initialized.")
    required_role: str | None = None
    if requested_id.strip().lower() == "auto":
        actual_role = effective_role(role, complexity_text, policy.complexity_threshold)
        required_role = actual_role
        role_map = json.loads(policy.role_models_json or "{}")
        target = role_map.get(actual_role) or role_map.get(role)
        if not target:
            raise ProviderFailure(
                "model_not_available", f"No model is configured for {actual_role} tasks."
            )
        provider, model_id = provider_model_id(target)
    else:
        provider, model_id = provider_model_id(requested_id.strip())

    choice = next(
        (item for item in profiles if item.provider == provider and item.model_id == model_id),
        None,
    )
    if choice is None:
        raise ProviderFailure("model_not_available", "The selected model is not available.")
    if not choice.configured:
        message = (
            "Configure OPENAI_API_KEY to use this OpenAI model."
            if choice.provider == "openai"
            else "Configure GEMINI_API_KEY and confirm paid Gemini billing to use this model."
        )
        raise ProviderFailure("provider_not_configured", message)
    if not choice.capabilities.intersection({"text"}):
        raise ProviderFailure(
            "model_capability_unsupported", "The selected model does not support text chat."
        )
    if not choice.enabled:
        raise ProviderFailure("model_not_available", "The selected model is disabled.")
    if required_role and required_role not in choice.roles:
        raise ProviderFailure(
            "model_role_unsupported",
            "The selected route is not assigned to that logical model role.",
        )
    if require_tools and not {"tools", "structured_outputs"} <= choice.capabilities:
        raise ProviderFailure(
            "model_capability_unsupported", "The selected model cannot safely plan tool calls."
        )
    return choice


def active_price(session: Session, choice: ModelChoice, now: datetime | None = None) -> ModelPrice:
    current = now or utc_now()
    price = session.scalar(
        select(ModelPrice)
        .where(
            ModelPrice.provider == choice.provider,
            ModelPrice.model_id == choice.model_id,
            ModelPrice.effective_from <= current,
            (ModelPrice.effective_until.is_(None)) | (ModelPrice.effective_until > current),
        )
        .order_by(ModelPrice.effective_from.desc())
        .limit(1)
    )
    if price is None or price.billing_unit != "tokens" or price.currency != "USD":
        raise ProviderFailure(
            "pricing_unknown",
            "No current USD token price is configured for this model; the call was blocked.",
        )
    return price


class CostManager:
    """Serialized pre-call reservations and reconciliation for provider requests."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def reserve(
        self,
        choice: ModelChoice,
        scope: UsageScope,
        input_items: Any,
        tools: Any,
    ) -> Reservation:
        now = utc_now()
        request_tokens = request_token_upper_bound(input_items, tools)
        session = self.database.session_factory()
        try:
            # This singleton UPDATE acquires SQLite's writer reservation before any budget reads,
            # so concurrent requests cannot both spend the same remaining balance.
            session.execute(
                update(UsagePolicy)
                .where(UsagePolicy.id == 1)
                .values(revision=UsagePolicy.revision + 1)
            )
            policy = session.get(UsagePolicy, 1)
            if policy is None:
                raise ProviderFailure(
                    "budget_not_configured", "Set a budget before using a provider."
                )
            if (
                policy.daily_limit_micros <= 0
                or policy.monthly_limit_micros <= 0
                or policy.task_limit_micros <= 0
            ):
                raise ProviderFailure(
                    "budget_not_configured",
                    "Set positive daily, monthly, and per-task USD limits before provider use.",
                )
            price = active_price(session, choice, now)
            output_limit = min(policy.max_output_tokens, choice.max_output_tokens)
            if request_tokens + output_limit > choice.max_context_tokens:
                raise ProviderFailure(
                    "model_context_exceeded",
                    "The bounded request and output cap exceed the selected model context limit.",
                )
            reserve_micros = (
                calculate_cost_micros(
                    request_tokens,
                    output_limit,
                    Decimal(price.input_usd_per_million),
                    Decimal(price.output_usd_per_million),
                )
                + price.minimum_charge_micros
            )
            day_start = datetime.combine(now.date(), time.min, tzinfo=UTC)
            month_start = datetime(now.year, now.month, 1, tzinfo=UTC)
            used_today = self._used_since(session, day_start)
            used_month = self._used_since(session, month_start)
            used_scope = self._used_scope(session, scope.scope_id)
            call_count = (
                session.scalar(
                    select(func.count(UsageRecord.id)).where(
                        UsageRecord.budget_scope_id == scope.scope_id
                    )
                )
                or 0
            )
            reason = None
            if used_today + reserve_micros > policy.daily_limit_micros:
                reason = "daily_budget_exhausted"
            elif used_month + reserve_micros > policy.monthly_limit_micros:
                reason = "monthly_budget_exhausted"
            elif used_scope + reserve_micros > policy.task_limit_micros:
                reason = "task_budget_exhausted"
            elif call_count >= policy.max_model_calls_per_task:
                reason = "model_call_limit_reached"
            record = UsageRecord(
                id=str(uuid4()),
                provider=choice.provider,
                model_id=choice.model_id,
                operation=scope.operation,
                budget_scope_id=scope.scope_id,
                task_id=scope.task_id,
                conversation_id=scope.conversation_id,
                status="rejected" if reason else "reserved",
                input_tokens=None,
                output_tokens=None,
                cached_input_tokens=None,
                other_units_json="{}",
                reserved_micros=0 if reason else reserve_micros,
                estimated_micros=reserve_micros,
                confirmed_micros=None,
                currency="USD",
                input_rate_snapshot=price.input_usd_per_million,
                output_rate_snapshot=price.output_usd_per_million,
                cached_rate_snapshot=price.cached_input_usd_per_million,
                minimum_charge_snapshot_micros=price.minimum_charge_micros,
                pricing_source_url=price.source_url,
                estimate_basis=(
                    f"UTF-8 input upper bound ({request_tokens} tokens) + "
                    f"{output_limit} output-token cap"
                ),
                latency_ms=None,
                error_code=reason,
                created_at=now,
                finished_at=now if reason else None,
            )
            session.add(record)
            session.commit()
            if reason:
                raise ProviderFailure(
                    "budget_exhausted" if "budget" in reason else reason,
                    "The provider request was blocked by a configured local cost or call limit.",
                )
            return Reservation(
                record.id, choice.provider, choice.model_id, output_limit, reserve_micros
            )
        except ProviderFailure:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception("cost reservation failed safely")
            raise ProviderFailure(
                "budget_unavailable", "The local budget could not be reserved."
            ) from None
        finally:
            session.close()

    @staticmethod
    def _used_since(session: Session, start: datetime) -> int:
        basis = case(
            (
                UsageRecord.status == "settled",
                func.coalesce(UsageRecord.confirmed_micros, UsageRecord.estimated_micros, 0),
            ),
            (UsageRecord.status.in_(("reserved", "uncertain")), UsageRecord.reserved_micros),
            else_=0,
        )
        return int(
            session.scalar(
                select(func.coalesce(func.sum(basis), 0)).where(UsageRecord.created_at >= start)
            )
            or 0
        )

    @classmethod
    def _used_scope(cls, session: Session, scope_id: str) -> int:
        basis = case(
            (
                UsageRecord.status == "settled",
                func.coalesce(UsageRecord.confirmed_micros, UsageRecord.estimated_micros, 0),
            ),
            (UsageRecord.status.in_(("reserved", "uncertain")), UsageRecord.reserved_micros),
            else_=0,
        )
        return int(
            session.scalar(
                select(func.coalesce(func.sum(basis), 0)).where(
                    UsageRecord.budget_scope_id == scope_id
                )
            )
            or 0
        )

    def settle(
        self,
        reservation: Reservation,
        usage: TokenUsage | None,
        *,
        started_at: datetime,
        error_code: str | None = None,
    ) -> None:
        session = self.database.session_factory()
        try:
            record = session.get(UsageRecord, reservation.id)
            if record is None or record.status != "reserved":
                return
            now = utc_now()
            record.finished_at = now
            record.latency_ms = max(0, int((now - started_at).total_seconds() * 1000))
            record.error_code = error_code
            if usage is None:
                if error_code in {
                    "provider_authentication",
                    "model_not_available",
                    "model_capability_unsupported",
                    "provider_rate_limited",
                }:
                    record.status = "released"
                    record.reserved_micros = 0
                else:
                    record.status = "uncertain"
                session.commit()
                return
            input_tokens = max(0, int(usage.input_tokens or 0))
            output_tokens = max(0, int(usage.output_tokens or 0))
            cached_tokens = max(0, min(input_tokens, int(usage.cached_input_tokens or 0)))
            record.input_tokens = input_tokens
            record.output_tokens = output_tokens
            record.cached_input_tokens = cached_tokens
            estimate = (
                calculate_cost_micros(
                    input_tokens,
                    output_tokens,
                    Decimal(record.input_rate_snapshot),
                    Decimal(record.output_rate_snapshot),
                    cached_tokens,
                    Decimal(record.cached_rate_snapshot),
                )
                + record.minimum_charge_snapshot_micros
            )
            record.status = "settled"
            record.estimated_micros = estimate
            record.confirmed_micros = None
            # Reported token usage is not an invoice; preserve the estimate label.
            session.commit()
        except Exception:
            session.rollback()
            logger.exception("usage reconciliation failed")
        finally:
            session.close()


def ensure_openai_price_profiles(database: Database, settings: Settings) -> None:
    """Compatibility alias retained for explicit application startup wiring."""
    ensure_cost_catalog(database, settings)


def budget_snapshot(session: Session, *, now: datetime | None = None) -> dict[str, Any]:
    current = now or utc_now()
    policy = session.get(UsagePolicy, 1)
    if policy is None:
        return {
            "configured": False,
            "limits": {"daily_usd": "0.000000", "monthly_usd": "0.000000", "task_usd": "0.000000"},
            "today": {},
            "month": {},
            "warnings": ["Set positive budgets before any provider call."],
        }
    day_start = datetime.combine(current.date(), time.min, tzinfo=UTC)
    month_start = datetime(current.year, current.month, 1, tzinfo=UTC)

    def sums_since(start: datetime) -> tuple[int, int, int, int]:
        confirmed = int(
            session.scalar(
                select(func.coalesce(func.sum(UsageRecord.confirmed_micros), 0)).where(
                    UsageRecord.created_at >= start,
                    UsageRecord.status == "settled",
                )
            )
            or 0
        )
        estimated = int(
            session.scalar(
                select(func.coalesce(func.sum(UsageRecord.estimated_micros), 0)).where(
                    UsageRecord.created_at >= start,
                    UsageRecord.status == "settled",
                    UsageRecord.confirmed_micros.is_(None),
                )
            )
            or 0
        )
        pending = int(
            session.scalar(
                select(func.coalesce(func.sum(UsageRecord.reserved_micros), 0)).where(
                    UsageRecord.created_at >= start,
                    UsageRecord.status.in_(("reserved", "uncertain")),
                )
            )
            or 0
        )
        return confirmed, estimated, pending, confirmed + estimated + pending

    day_confirmed, day_estimated, day_pending, day_total = sums_since(day_start)
    month_confirmed, month_estimated, month_pending, month_total = sums_since(month_start)
    daily_limit = policy.daily_limit_micros
    month_limit = policy.monthly_limit_micros
    warnings: list[str] = []
    thresholds = json.loads(policy.warning_thresholds_json or "[]")
    for label, total, limit in (
        ("daily", day_total, daily_limit),
        ("monthly", month_total, month_limit),
    ):
        if limit > 0:
            percent = total * 100 / limit
            warnings.extend(
                f"{label.capitalize()} budget reached {threshold}% of its limit."
                for threshold in thresholds
                if percent >= threshold
            )
    return {
        "configured": daily_limit > 0 and month_limit > 0 and policy.task_limit_micros > 0,
        "currency": "USD",
        "limits": {
            "daily_usd": micros_to_usd(daily_limit),
            "monthly_usd": micros_to_usd(month_limit),
            "task_usd": micros_to_usd(policy.task_limit_micros),
            "max_output_tokens": policy.max_output_tokens,
            "max_model_calls_per_task": policy.max_model_calls_per_task,
            "warning_thresholds": thresholds,
            "fallback_enabled": policy.fallback_enabled,
            "role_models": json.loads(policy.role_models_json or "{}"),
            "fallback_models": json.loads(policy.fallback_models_json or "{}"),
            "complexity_threshold": policy.complexity_threshold,
        },
        "today": {
            "confirmed_usd": micros_to_usd(day_confirmed),
            "estimated_usd": micros_to_usd(day_estimated),
            "pending_or_uncertain_usd": micros_to_usd(day_pending),
            "used_usd": micros_to_usd(day_total),
            "remaining_usd": micros_to_usd(max(0, daily_limit - day_total)),
            "limit_usd": micros_to_usd(daily_limit),
        },
        "month": {
            "confirmed_usd": micros_to_usd(month_confirmed),
            "estimated_usd": micros_to_usd(month_estimated),
            "pending_or_uncertain_usd": micros_to_usd(month_pending),
            "used_usd": micros_to_usd(month_total),
            "remaining_usd": micros_to_usd(max(0, month_limit - month_total)),
            "limit_usd": micros_to_usd(month_limit),
        },
        "warnings": list(dict.fromkeys(warnings)),
    }


def usage_dashboard(session: Session, *, limit: int = 50) -> dict[str, Any]:
    snapshot = budget_snapshot(session)
    records = list(
        session.scalars(select(UsageRecord).order_by(UsageRecord.created_at.desc()).limit(limit))
    )
    by_provider: dict[str, int] = {}
    by_model: dict[str, int] = {}
    by_scope: dict[str, int] = {}
    for record in session.scalars(select(UsageRecord).where(UsageRecord.status != "rejected")):
        amount = (
            record.estimated_micros or 0 if record.status == "settled" else record.reserved_micros
        )
        by_provider[record.provider] = by_provider.get(record.provider, 0) + amount
        key = f"{record.provider}:{record.model_id}"
        by_model[key] = by_model.get(key, 0) + amount
        if record.task_id:
            by_scope[record.task_id] = by_scope.get(record.task_id, 0) + amount
        elif record.budget_scope_id:
            by_scope[record.budget_scope_id] = by_scope.get(record.budget_scope_id, 0) + amount
    return {
        **snapshot,
        "by_provider": [
            {"provider": name, "estimated_usd": micros_to_usd(amount)}
            for name, amount in sorted(by_provider.items(), key=lambda item: item[1], reverse=True)
        ],
        "by_model": [
            {"model": name, "estimated_usd": micros_to_usd(amount)}
            for name, amount in sorted(by_model.items(), key=lambda item: item[1], reverse=True)
        ],
        "most_expensive_tasks": [
            {"scope_id": scope[:12], "estimated_usd": micros_to_usd(amount)}
            for scope, amount in sorted(by_scope.items(), key=lambda item: item[1], reverse=True)[
                :10
            ]
        ],
        "recent": [
            {
                "id": record.id,
                "provider": record.provider,
                "model_id": record.model_id,
                "operation": record.operation,
                "task_id": record.task_id,
                "conversation_id": record.conversation_id,
                "status": record.status,
                "input_tokens": record.input_tokens,
                "output_tokens": record.output_tokens,
                "estimated_usd": micros_to_usd(record.estimated_micros or 0),
                "confirmed_usd": (
                    micros_to_usd(record.confirmed_micros)
                    if record.confirmed_micros is not None
                    else None
                ),
                "reserved_usd": micros_to_usd(record.reserved_micros),
                "currency": record.currency,
                "latency_ms": record.latency_ms,
                "error_code": record.error_code,
                "estimate_basis": record.estimate_basis,
                "created_at": record.created_at,
            }
            for record in records
        ],
    }
