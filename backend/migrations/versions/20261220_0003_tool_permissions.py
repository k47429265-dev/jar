"""Add exact-action tool approvals and operational audit records."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261220_0003"
down_revision = "20261220_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tool_approvals",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tool_name", sa.String(length=64), nullable=False),
        sa.Column("action_hash", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.String(length=240), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'consumed', 'expired')",
            name="ck_tool_approvals_status",
        ),
    )
    op.create_index("ix_tool_approvals_status_expires", "tool_approvals", ["status", "expires_at"])
    op.create_table(
        "tool_audit_records",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tool_name", sa.String(length=64), nullable=False),
        sa.Column("action_hash", sa.String(length=64), nullable=False),
        sa.Column("risk", sa.String(length=32), nullable=False),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("summary", sa.String(length=240), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("length(action_hash) = 64", name="ck_tool_audit_hash_length"),
    )
    op.create_index("ix_tool_audit_created_at", "tool_audit_records", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_tool_audit_created_at", table_name="tool_audit_records")
    op.drop_table("tool_audit_records")
    op.drop_index("ix_tool_approvals_status_expires", table_name="tool_approvals")
    op.drop_table("tool_approvals")
