"""Add durable agent tasks, runs, steps, dependencies, checkpoints and events."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261220_0004"
down_revision = "20261220_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_tasks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.String(36),
            sa.ForeignKey("conversations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("request_text", sa.Text(), nullable=False),
        sa.Column("model_id", sa.String(120), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("current_operation", sa.String(240), nullable=True),
        sa.Column("result_summary", sa.Text(), nullable=True),
        sa.Column("pending_question", sa.String(500), nullable=True),
        sa.Column("input_response", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued','planning','running','paused','waiting_for_approval',"
            "'waiting_for_input','verifying','completed','failed','cancel_requested',"
            "'canceled','reconciliation_required')",
            name="ck_agent_tasks_status",
        ),
    )
    op.create_index("ix_agent_tasks_updated_at", "agent_tasks", ["updated_at"])

    op.create_table(
        "agent_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "task_id",
            sa.String(36),
            sa.ForeignKey("agent_tasks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("iteration_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("last_error_code", sa.String(64), nullable=True),
        sa.CheckConstraint(
            "status IN ('active','completed','failed','canceled','interrupted')",
            name="ck_agent_runs_status",
        ),
    )
    op.create_index("ix_agent_runs_task_started", "agent_runs", ["task_id", "started_at"])

    op.create_table(
        "task_steps",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "task_id",
            sa.String(36),
            sa.ForeignKey("agent_tasks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("tool_name", sa.String(64), nullable=False),
        sa.Column("arguments_json", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("action_hash", sa.String(64), nullable=True),
        sa.Column("approval_id", sa.String(36), nullable=True),
        sa.Column("result_summary", sa.String(240), nullable=True),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("error_message", sa.String(500), nullable=True),
        sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending','running','waiting_for_approval','succeeded',"
            "'failed','skipped','reconciliation_required')",
            name="ck_task_steps_status",
        ),
        sa.UniqueConstraint("task_id", "ordinal", name="uq_task_steps_ordinal"),
    )
    op.create_index("ix_task_steps_task_status", "task_steps", ["task_id", "status", "ordinal"])

    op.create_table(
        "task_step_dependencies",
        sa.Column(
            "step_id",
            sa.String(36),
            sa.ForeignKey("task_steps.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "depends_on_step_id",
            sa.String(36),
            sa.ForeignKey("task_steps.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.CheckConstraint("step_id != depends_on_step_id", name="ck_task_dependencies_not_self"),
    )

    op.create_table(
        "task_checkpoints",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "task_id",
            sa.String(36),
            sa.ForeignKey("agent_tasks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "step_id",
            sa.String(36),
            sa.ForeignKey("task_steps.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("action_hash", sa.String(64), nullable=False),
        sa.Column("state", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "state IN ('intent','completed','failed','reconciliation_required')",
            name="ck_task_checkpoints_state",
        ),
    )
    op.create_index("ix_task_checkpoints_task_state", "task_checkpoints", ["task_id", "state"])

    op.create_table(
        "task_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "task_id",
            sa.String(36),
            sa.ForeignKey("agent_tasks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("message", sa.String(500), nullable=False),
        sa.Column("step_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_task_events_task_id", "task_events", ["task_id", "id"])

    with op.batch_alter_table("tool_approvals") as batch:
        batch.add_column(sa.Column("task_id", sa.String(36), nullable=True))
        batch.add_column(sa.Column("task_step_id", sa.String(36), nullable=True))
        batch.create_foreign_key(
            "fk_tool_approvals_task_id", "agent_tasks", ["task_id"], ["id"], ondelete="CASCADE"
        )
        batch.create_foreign_key(
            "fk_tool_approvals_task_step_id",
            "task_steps",
            ["task_step_id"],
            ["id"],
            ondelete="CASCADE",
        )


def downgrade() -> None:
    with op.batch_alter_table("tool_approvals") as batch:
        batch.drop_constraint("fk_tool_approvals_task_step_id", type_="foreignkey")
        batch.drop_constraint("fk_tool_approvals_task_id", type_="foreignkey")
        batch.drop_column("task_step_id")
        batch.drop_column("task_id")
    op.drop_index("ix_task_events_task_id", table_name="task_events")
    op.drop_table("task_events")
    op.drop_index("ix_task_checkpoints_task_state", table_name="task_checkpoints")
    op.drop_table("task_checkpoints")
    op.drop_table("task_step_dependencies")
    op.drop_index("ix_task_steps_task_status", table_name="task_steps")
    op.drop_table("task_steps")
    op.drop_index("ix_agent_runs_task_started", table_name="agent_runs")
    op.drop_table("agent_runs")
    op.drop_index("ix_agent_tasks_updated_at", table_name="agent_tasks")
    op.drop_table("agent_tasks")
