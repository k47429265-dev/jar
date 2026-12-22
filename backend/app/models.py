"""SQLAlchemy models for Phase 02 application settings and conversations."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Declarative metadata used by Alembic for schema inspection."""


class UTCDateTime(TypeDecorator[datetime]):
    """Store UTC timestamps consistently and return timezone-aware values."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        del dialect
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        del dialect
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


class ApplicationSettings(Base):
    """A singleton, non-secret application preference record."""

    __tablename__ = "application_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_application_settings_singleton"),
        CheckConstraint(
            "theme IN ('system', 'light', 'dark')", name="ck_application_settings_theme"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    theme: Mapped[str] = mapped_column(
        String(16), nullable=False, default="system", server_default=text("'system'")
    )
    confirm_before_delete: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.current_timestamp(),
        onupdate=lambda: datetime.now(UTC),
    )


class Conversation(Base):
    """One persisted conversation and its ordered messages."""

    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint("length(trim(title)) > 0", name="ck_conversations_title_nonempty"),
        CheckConstraint("length(title) <= 120", name="ck_conversations_title_max_length"),
        Index("ix_conversations_updated_at_id", "updated_at", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False, default="New conversation")
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.current_timestamp(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.current_timestamp(),
        onupdate=lambda: datetime.now(UTC),
    )
    messages: Mapped[list[Message]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="(Message.created_at, Message.id)",
    )


class CreativeArtifact(Base):
    """Registry metadata for a generated local downloadable asset."""

    __tablename__ = "creative_artifacts"
    __table_args__ = (
        CheckConstraint("length(sha256) = 64", name="ck_creative_artifacts_sha256"),
        CheckConstraint("size_bytes >= 0", name="ck_creative_artifacts_size"),
        Index("ix_creative_artifacts_created", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    filename: Mapped[str] = mapped_column(String(220), nullable=False)
    media_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class CreativeMediaJob(Base):
    """Persisted state for one bounded local creative generation task."""

    __tablename__ = "creative_media_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued','running','succeeded','failed','canceled')",
            name="ck_creative_media_jobs_status",
        ),
        CheckConstraint(
            "progress >= 0 AND progress <= 100", name="ck_creative_media_jobs_progress"
        ),
        Index("ix_creative_media_jobs_created", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(300), nullable=True)
    artifact_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("creative_artifacts.id", ondelete="SET NULL"), nullable=True
    )
    provider_metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class MemoryEntry(Base):
    """Explicit user-authored memory, optionally isolated to one project."""

    __tablename__ = "memory_entries"
    __table_args__ = (
        CheckConstraint(
            "category IN ('preference','profile','project','fact')", name="ck_memory_category"
        ),
        Index("ix_memory_scope_updated", "scope_type", "scope_id", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    category: Mapped[str] = mapped_column(String(24), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False, default="user")
    scope_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class KnowledgeDocument(Base):
    """Uploaded local document metadata; chunks are separately indexed for retrieval."""

    __tablename__ = "knowledge_documents"
    __table_args__ = (Index("ix_knowledge_scope_created", "scope_type", "scope_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    media_type: Mapped[str] = mapped_column(String(120), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False, default="user")
    scope_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    chunks: Mapped[list[KnowledgeChunk]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class KnowledgeChunk(Base):
    """Bounded searchable extracted text with original source location metadata."""

    __tablename__ = "knowledge_chunks"
    __table_args__ = (Index("ix_knowledge_chunks_document", "document_id", "ordinal"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False
    )
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    source_location: Mapped[str] = mapped_column(String(240), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    document: Mapped[KnowledgeDocument] = relationship(back_populates="chunks")


class ConversationSummary(Base):
    """Locally generated extractive context summary, refreshed as the conversation grows."""

    __tablename__ = "conversation_summaries"

    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class ToolApproval(Base):
    """Exact-action, expiring and single-use approval for a tool call."""

    __tablename__ = "tool_approvals"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'consumed', 'expired')",
            name="ck_tool_approvals_status",
        ),
        Index("ix_tool_approvals_status_expires", "status", "expires_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    action_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(String(240), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=lambda: datetime.now(UTC)
    )
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    task_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agent_tasks.id", ondelete="CASCADE"), nullable=True
    )
    task_step_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("task_steps.id", ondelete="CASCADE"), nullable=True
    )


class ToolAuditRecord(Base):
    """Operational metadata for every attempted tool execution; no raw arguments/results."""

    __tablename__ = "tool_audit_records"
    __table_args__ = (
        CheckConstraint("length(action_hash) = 64", name="ck_tool_audit_hash_length"),
        Index("ix_tool_audit_created_at", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    action_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    risk: Mapped[str] = mapped_column(String(32), nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    summary: Mapped[str] = mapped_column(String(240), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=lambda: datetime.now(UTC)
    )


class AgentTask(Base):
    """Durable user-visible task state and verified final summary."""

    __tablename__ = "agent_tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued','planning','running','paused','waiting_for_approval',"
            "'waiting_for_input','verifying','completed','failed','cancel_requested','canceled',"
            "'reconciliation_required')",
            name="ck_agent_tasks_status",
        ),
        Index("ix_agent_tasks_updated_at", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    conversation_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True
    )
    request_text: Mapped[str] = mapped_column(Text, nullable=False)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    current_operation: Mapped[str | None] = mapped_column(String(240), nullable=True)
    result_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    pending_question: Mapped[str | None] = mapped_column(String(500), nullable=True)
    input_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class AgentRun(Base):
    """One bounded execution attempt for a durable task."""

    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active','completed','failed','canceled','interrupted')",
            name="ck_agent_runs_status",
        ),
        Index("ix_agent_runs_task_started", "task_id", "started_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent_tasks.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    iteration_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)


class TaskStep(Base):
    """One registry-backed action in a persisted dependency-ordered plan."""

    __tablename__ = "task_steps"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','running','waiting_for_approval','succeeded','failed',"
            "'skipped','reconciliation_required')",
            name="ck_task_steps_status",
        ),
        UniqueConstraint("task_id", "ordinal", name="uq_task_steps_ordinal"),
        Index("ix_task_steps_task_status", "task_id", "status", "ordinal"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent_tasks.id", ondelete="CASCADE"), nullable=False
    )
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    arguments_json: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    action_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approval_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    result_summary: Mapped[str | None] = mapped_column(String(240), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class TaskStepDependency(Base):
    """Directed dependency between two steps in the same persisted plan."""

    __tablename__ = "task_step_dependencies"

    step_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("task_steps.id", ondelete="CASCADE"), primary_key=True
    )
    depends_on_step_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("task_steps.id", ondelete="CASCADE"), primary_key=True
    )


class TaskCheckpoint(Base):
    """Durable pre-dispatch intent and post-dispatch reconciliation record."""

    __tablename__ = "task_checkpoints"
    __table_args__ = (
        CheckConstraint(
            "state IN ('intent','completed','failed','reconciliation_required')",
            name="ck_task_checkpoints_state",
        ),
        Index("ix_task_checkpoints_task_state", "task_id", "state"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent_tasks.id", ondelete="CASCADE"), nullable=False
    )
    step_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("task_steps.id", ondelete="CASCADE"), nullable=False
    )
    action_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(24), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class TaskEvent(Base):
    """Append-only, sanitized task progress event for history and polling."""

    __tablename__ = "task_events"
    __table_args__ = (Index("ix_task_events_task_id", "task_id", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent_tasks.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    step_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class Message(Base):
    """A user- or assistant-attributed text entry in a conversation."""

    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role"),
        CheckConstraint("length(content) > 0", name="ck_messages_content_nonempty"),
        Index("ix_messages_conversation_created_id", "conversation_id", "created_at", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    model_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.current_timestamp(),
    )
    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class UsagePolicy(Base):
    """Owner-configured spend limits and conservative routing controls."""

    __tablename__ = "usage_policy"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_usage_policy_singleton"),
        CheckConstraint("daily_limit_micros >= 0", name="ck_usage_daily_nonnegative"),
        CheckConstraint("monthly_limit_micros >= 0", name="ck_usage_monthly_nonnegative"),
        CheckConstraint("task_limit_micros >= 0", name="ck_usage_task_nonnegative"),
        CheckConstraint("max_output_tokens BETWEEN 128 AND 8192", name="ck_usage_output_tokens"),
        CheckConstraint("max_model_calls_per_task BETWEEN 1 AND 100", name="ck_usage_model_calls"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    daily_limit_micros: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    monthly_limit_micros: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    task_limit_micros: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=2048)
    max_model_calls_per_task: Mapped[int] = mapped_column(Integer, nullable=False, default=12)
    warning_thresholds_json: Mapped[str] = mapped_column(
        Text, nullable=False, default="[50,75,90]", server_default=text("'[50,75,90]'")
    )
    role_models_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default='{"simple":"openai:gpt-6-luna","general":"openai:gpt-6-luna",'
        '"complex":"openai:gpt-6.1-terra","planning":"openai:gpt-6-luna"}',
        server_default=text("'{}'"),
    )
    fallback_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )
    fallback_models_json: Mapped[str] = mapped_column(
        Text, nullable=False, default="{}", server_default=text("'{}'")
    )
    complexity_threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=900)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class ModelProfile(Base):
    """Configurable, non-secret model capability and privacy metadata."""

    __tablename__ = "model_profiles"
    __table_args__ = (
        UniqueConstraint("provider", "model_id", name="uq_model_profile_provider_model"),
        Index("ix_model_profiles_enabled", "enabled", "provider"),
        CheckConstraint("max_context_tokens > 0", name="ck_model_profile_context_positive"),
        CheckConstraint("max_output_tokens BETWEEN 128 AND 128000", name="ck_model_profile_output"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    roles_json: Mapped[str] = mapped_column(Text, nullable=False)
    capabilities_json: Mapped[str] = mapped_column(Text, nullable=False)
    privacy_class: Mapped[str] = mapped_column(String(80), nullable=False)
    privacy_notice: Mapped[str] = mapped_column(String(400), nullable=False)
    max_context_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    max_output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class ModelPrice(Base):
    """Effective-dated text-token pricing and its verifiable source."""

    __tablename__ = "model_prices"
    __table_args__ = (
        Index("ix_model_prices_lookup", "provider", "model_id", "effective_from"),
        CheckConstraint("input_usd_per_million >= 0", name="ck_model_price_input_nonnegative"),
        CheckConstraint("output_usd_per_million >= 0", name="ck_model_price_output_nonnegative"),
        CheckConstraint(
            "cached_input_usd_per_million >= 0", name="ck_model_price_cache_nonnegative"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    billing_unit: Mapped[str] = mapped_column(String(32), nullable=False, default="tokens")
    input_usd_per_million: Mapped[Any] = mapped_column(Numeric(18, 9), nullable=False)
    output_usd_per_million: Mapped[Any] = mapped_column(Numeric(18, 9), nullable=False)
    cached_input_usd_per_million: Mapped[Any] = mapped_column(
        Numeric(18, 9), nullable=False, default=0
    )
    minimum_charge_micros: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    additional_charges_json: Mapped[str] = mapped_column(
        Text, nullable=False, default="{}", server_default=text("'{}'")
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    source_url: Mapped[str] = mapped_column(String(500), nullable=False)
    effective_from: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    effective_until: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class UsageRecord(Base):
    """One pre-call reservation and its eventual confirmed or estimated usage."""

    __tablename__ = "usage_records"
    __table_args__ = (
        CheckConstraint(
            "status IN ('reserved','settled','uncertain','released','rejected')",
            name="ck_usage_records_status",
        ),
        CheckConstraint("reserved_micros >= 0", name="ck_usage_reserved_nonnegative"),
        Index("ix_usage_created_status", "created_at", "status"),
        Index("ix_usage_scope_created", "budget_scope_id", "created_at"),
        Index("ix_usage_task_created", "task_id", "created_at"),
        Index("ix_usage_provider_model_created", "provider", "model_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    operation: Mapped[str] = mapped_column(String(40), nullable=False)
    budget_scope_id: Mapped[str] = mapped_column(String(64), nullable=False)
    task_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agent_tasks.id", ondelete="SET NULL"), nullable=True
    )
    conversation_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cached_input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    other_units_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    reserved_micros: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_micros: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confirmed_micros: Mapped[int | None] = mapped_column(Integer, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    input_rate_snapshot: Mapped[Any] = mapped_column(Numeric(18, 9), nullable=False)
    output_rate_snapshot: Mapped[Any] = mapped_column(Numeric(18, 9), nullable=False)
    cached_rate_snapshot: Mapped[Any] = mapped_column(Numeric(18, 9), nullable=False)
    minimum_charge_snapshot_micros: Mapped[int] = mapped_column(Integer, nullable=False)
    pricing_source_url: Mapped[str] = mapped_column(String(500), nullable=False)
    estimate_basis: Mapped[str] = mapped_column(String(120), nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
