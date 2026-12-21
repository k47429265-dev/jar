"""Add model catalog, pricing, budgets, reservations and usage ledger."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261220_0005"
down_revision = "20261220_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "usage_policy",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("daily_limit_micros", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("monthly_limit_micros", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("task_limit_micros", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_output_tokens", sa.Integer(), nullable=False, server_default="2048"),
        sa.Column("max_model_calls_per_task", sa.Integer(), nullable=False, server_default="12"),
        sa.Column(
            "warning_thresholds_json",
            sa.Text(),
            nullable=False,
            server_default="'[50,75,90]'",
        ),
        sa.Column("role_models_json", sa.Text(), nullable=False, server_default="'{}'"),
        sa.Column("fallback_enabled", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("fallback_models_json", sa.Text(), nullable=False, server_default="'{}'"),
        sa.Column("complexity_threshold", sa.Integer(), nullable=False, server_default="900"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_usage_policy_singleton"),
        sa.CheckConstraint("daily_limit_micros >= 0", name="ck_usage_daily_nonnegative"),
        sa.CheckConstraint("monthly_limit_micros >= 0", name="ck_usage_monthly_nonnegative"),
        sa.CheckConstraint("task_limit_micros >= 0", name="ck_usage_task_nonnegative"),
        sa.CheckConstraint("max_output_tokens BETWEEN 128 AND 8192", name="ck_usage_output_tokens"),
        sa.CheckConstraint(
            "max_model_calls_per_task BETWEEN 1 AND 100", name="ck_usage_model_calls"
        ),
    )

    op.create_table(
        "model_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model_id", sa.String(120), nullable=False),
        sa.Column("label", sa.String(160), nullable=False),
        sa.Column("roles_json", sa.Text(), nullable=False),
        sa.Column("capabilities_json", sa.Text(), nullable=False),
        sa.Column("privacy_class", sa.String(80), nullable=False),
        sa.Column("privacy_notice", sa.String(400), nullable=False),
        sa.Column("max_context_tokens", sa.Integer(), nullable=False),
        sa.Column("max_output_tokens", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("provider", "model_id", name="uq_model_profile_provider_model"),
        sa.CheckConstraint("max_context_tokens > 0", name="ck_model_profile_context_positive"),
        sa.CheckConstraint(
            "max_output_tokens BETWEEN 128 AND 128000", name="ck_model_profile_output"
        ),
    )
    op.create_index("ix_model_profiles_enabled", "model_profiles", ["enabled", "provider"])

    op.create_table(
        "model_prices",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model_id", sa.String(120), nullable=False),
        sa.Column("billing_unit", sa.String(32), nullable=False, server_default="tokens"),
        sa.Column("input_usd_per_million", sa.Numeric(18, 9), nullable=False),
        sa.Column("output_usd_per_million", sa.Numeric(18, 9), nullable=False),
        sa.Column(
            "cached_input_usd_per_million", sa.Numeric(18, 9), nullable=False, server_default="0"
        ),
        sa.Column("minimum_charge_micros", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("additional_charges_json", sa.Text(), nullable=False, server_default="'{}'"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("source_url", sa.String(500), nullable=False),
        sa.Column("effective_from", sa.DateTime(), nullable=False),
        sa.Column("effective_until", sa.DateTime(), nullable=True),
        sa.Column("recorded_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("input_usd_per_million >= 0", name="ck_model_price_input_nonnegative"),
        sa.CheckConstraint("output_usd_per_million >= 0", name="ck_model_price_output_nonnegative"),
        sa.CheckConstraint(
            "cached_input_usd_per_million >= 0", name="ck_model_price_cache_nonnegative"
        ),
    )
    op.create_index(
        "ix_model_prices_lookup", "model_prices", ["provider", "model_id", "effective_from"]
    )

    op.create_table(
        "usage_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model_id", sa.String(120), nullable=False),
        sa.Column("operation", sa.String(40), nullable=False),
        sa.Column("budget_scope_id", sa.String(64), nullable=False),
        sa.Column(
            "task_id",
            sa.String(36),
            sa.ForeignKey("agent_tasks.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "conversation_id",
            sa.String(36),
            sa.ForeignKey("conversations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("cached_input_tokens", sa.Integer(), nullable=True),
        sa.Column("other_units_json", sa.Text(), nullable=False, server_default="'{}'"),
        sa.Column("reserved_micros", sa.Integer(), nullable=False),
        sa.Column("estimated_micros", sa.Integer(), nullable=True),
        sa.Column("confirmed_micros", sa.Integer(), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("input_rate_snapshot", sa.Numeric(18, 9), nullable=False),
        sa.Column("output_rate_snapshot", sa.Numeric(18, 9), nullable=False),
        sa.Column("cached_rate_snapshot", sa.Numeric(18, 9), nullable=False),
        sa.Column("minimum_charge_snapshot_micros", sa.Integer(), nullable=False),
        sa.Column("pricing_source_url", sa.String(500), nullable=False),
        sa.Column("estimate_basis", sa.String(120), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "status IN ('reserved','settled','uncertain','released','rejected')",
            name="ck_usage_records_status",
        ),
        sa.CheckConstraint("reserved_micros >= 0", name="ck_usage_reserved_nonnegative"),
    )
    op.create_index("ix_usage_created_status", "usage_records", ["created_at", "status"])
    op.create_index("ix_usage_scope_created", "usage_records", ["budget_scope_id", "created_at"])
    op.create_index("ix_usage_task_created", "usage_records", ["task_id", "created_at"])
    op.create_index(
        "ix_usage_provider_model_created", "usage_records", ["provider", "model_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_usage_provider_model_created", table_name="usage_records")
    op.drop_index("ix_usage_task_created", table_name="usage_records")
    op.drop_index("ix_usage_scope_created", table_name="usage_records")
    op.drop_index("ix_usage_created_status", table_name="usage_records")
    op.drop_table("usage_records")
    op.drop_index("ix_model_prices_lookup", table_name="model_prices")
    op.drop_table("model_prices")
    op.drop_index("ix_model_profiles_enabled", table_name="model_profiles")
    op.drop_table("model_profiles")
    op.drop_table("usage_policy")
