"""Persistence-backed exact-action approvals and minimal operational audit records."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import ToolApproval, ToolAuditRecord
from app.tools import ApprovalGrant, PreparedToolCall, ToolOutcome


class ApprovalService:
    """Issue, decide, expire, and consume one-time approvals bound to exact actions."""

    def __init__(self, session: Session, *, ttl_seconds: int = 300) -> None:
        if not 30 <= ttl_seconds <= 1800:
            raise ValueError("Approval lifetime must be between 30 and 1800 seconds")
        self.session = session
        self.ttl_seconds = ttl_seconds

    def request(
        self,
        prepared: PreparedToolCall,
        summary: str,
        *,
        task_id: str | None = None,
        task_step_id: str | None = None,
    ) -> ToolApproval:
        """Persist a pending approval with no raw arguments or file contents."""
        now = datetime.now(UTC)
        record = ToolApproval(
            id=str(uuid4()),
            tool_name=prepared.definition.name,
            action_hash=prepared.action_hash,
            summary=summary[:240],
            status="pending",
            created_at=now,
            expires_at=now + timedelta(seconds=self.ttl_seconds),
            task_id=task_id,
            task_step_id=task_step_id,
        )
        self.session.add(record)
        self.session.commit()
        return record

    def decide(self, approval_id: str, *, approve: bool) -> ToolApproval | None:
        """Accept one human decision only while the exact-action request is pending."""
        now = datetime.now(UTC)
        record = self.session.get(ToolApproval, approval_id)
        if record is None or record.status != "pending":
            return record
        if record.expires_at <= now:
            self.session.execute(
                update(ToolApproval)
                .where(ToolApproval.id == approval_id, ToolApproval.status == "pending")
                .values(status="expired")
            )
        else:
            self.session.execute(
                update(ToolApproval)
                .where(
                    ToolApproval.id == approval_id,
                    ToolApproval.status == "pending",
                    ToolApproval.expires_at > now,
                )
                .values(status="approved" if approve else "rejected", decided_at=now)
            )
        self.session.commit()
        return self.session.get(ToolApproval, approval_id)

    def consume(self, prepared: PreparedToolCall, approval_id: str) -> ApprovalGrant | None:
        """Atomically consume only a still-live approval for the exact canonical action."""
        now = datetime.now(UTC)
        record = self.session.get(ToolApproval, approval_id)
        if record is None or record.status != "approved":
            return None
        if (
            record.tool_name != prepared.definition.name
            or record.action_hash != prepared.action_hash
        ):
            return None
        consumed = self.session.execute(
            update(ToolApproval)
            .where(
                ToolApproval.id == approval_id,
                ToolApproval.status == "approved",
                ToolApproval.tool_name == prepared.definition.name,
                ToolApproval.action_hash == prepared.action_hash,
                ToolApproval.expires_at > now,
            )
            .values(status="consumed")
        )
        self.session.commit()
        if consumed.rowcount != 1:
            self.session.execute(
                update(ToolApproval)
                .where(
                    ToolApproval.id == approval_id,
                    ToolApproval.status == "approved",
                    ToolApproval.expires_at <= now,
                )
                .values(status="expired")
            )
            self.session.commit()
            return None
        return ApprovalGrant(
            approval_id=record.id,
            tool_name=record.tool_name,
            action_hash=record.action_hash,
        )


def record_tool_outcome(
    session: Session,
    prepared: PreparedToolCall,
    outcome: ToolOutcome,
) -> ToolAuditRecord:
    """Store only operational metadata, action digest and sanitized summary."""
    record = ToolAuditRecord(
        id=str(uuid4()),
        tool_name=prepared.definition.name,
        action_hash=prepared.action_hash,
        risk=prepared.definition.risk,
        outcome=outcome.status,
        summary=(outcome.audit_summary or outcome.message or outcome.status)[:240],
        created_at=datetime.now(UTC),
    )
    session.add(record)
    session.commit()
    return record
