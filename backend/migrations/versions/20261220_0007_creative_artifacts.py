"""Add the creative artifact registry and asynchronous media jobs."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261220_0007"
down_revision = "20261220_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "creative_artifacts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("filename", sa.String(220), nullable=False),
        sa.Column("media_type", sa.String(120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("metadata_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("length(sha256) = 64", name="ck_creative_artifacts_sha256"),
        sa.CheckConstraint("size_bytes >= 0", name="ck_creative_artifacts_size"),
    )
    op.create_index("ix_creative_artifacts_created", "creative_artifacts", ["created_at"])
    op.create_table(
        "creative_media_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="queued"),
        sa.Column("progress", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(64)),
        sa.Column("error_message", sa.String(300)),
        sa.Column(
            "artifact_id",
            sa.String(36),
            sa.ForeignKey("creative_artifacts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("provider_metadata_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime()),
        sa.CheckConstraint(
            "status IN ('queued','running','succeeded','failed','canceled')",
            name="ck_creative_media_jobs_status",
        ),
        sa.CheckConstraint(
            "progress >= 0 AND progress <= 100", name="ck_creative_media_jobs_progress"
        ),
    )
    op.create_index("ix_creative_media_jobs_created", "creative_media_jobs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_creative_media_jobs_created", table_name="creative_media_jobs")
    op.drop_table("creative_media_jobs")
    op.drop_index("ix_creative_artifacts_created", table_name="creative_artifacts")
    op.drop_table("creative_artifacts")
