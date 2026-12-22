"""Add explicit memory, searchable document chunks, and summaries."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261220_0006"
down_revision = "20261220_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "memory_entries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("category", sa.String(24), nullable=False),
        sa.Column("scope_type", sa.String(16), nullable=False, server_default="user"),
        sa.Column("scope_id", sa.String(64)),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "category IN ('preference','profile','project','fact')", name="ck_memory_category"
        ),
    )
    op.create_index(
        "ix_memory_scope_updated", "memory_entries", ["scope_type", "scope_id", "updated_at"]
    )
    op.create_table(
        "knowledge_documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("media_type", sa.String(120), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("scope_type", sa.String(16), nullable=False, server_default="user"),
        sa.Column("scope_id", sa.String(64)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index(
        "ix_knowledge_scope_created",
        "knowledge_documents",
        ["scope_type", "scope_id", "created_at"],
    )
    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "document_id",
            sa.String(36),
            sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("source_location", sa.String(240), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
    )
    op.create_index("ix_knowledge_chunks_document", "knowledge_chunks", ["document_id", "ordinal"])
    op.create_table(
        "conversation_summaries",
        sa.Column(
            "conversation_id",
            sa.String(36),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("conversation_summaries")
    op.drop_index("ix_knowledge_chunks_document", table_name="knowledge_chunks")
    op.drop_table("knowledge_chunks")
    op.drop_index("ix_knowledge_scope_created", table_name="knowledge_documents")
    op.drop_table("knowledge_documents")
    op.drop_index("ix_memory_scope_updated", table_name="memory_entries")
    op.drop_table("memory_entries")
