"""Phase 05 tool registry, permission, workspace, and approval regressions."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from app.config import ApprovedWorkspace
from app.models import ToolAuditRecord
from app.tool_permissions import ApprovalService, record_tool_outcome
from app.tools import (
    ApprovalGrant,
    CalculatorOutput,
    ProjectCatalog,
    ToolContext,
    ToolDefinition,
    ToolOutcome,
    ToolRegistry,
    ToolRequestError,
    ToolRisk,
    _evaluate_calculator,
    create_tool_registry,
)
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select


def _workspace(path: Path, *, permissions: set[str] | None = None) -> ApprovedWorkspace:
    return ApprovedWorkspace(
        id="docs",
        name="Docs",
        path=path,
        permissions=permissions or {"read"},
    )


def test_registry_lists_supported_tools_and_project_listing_is_truthful() -> None:
    registry = create_tool_registry()
    assert {tool.name for tool in registry.discover()} == {
        "current_datetime",
        "calculator",
        "project_list",
        "workspace_list",
        "workspace_read_file",
        "workspace_create_file",
    }
    context = ToolContext((), ProjectCatalog())
    prepared = registry.prepare("project_list", "{}")
    outcome = asyncio.run(registry.dispatch(prepared, context))
    assert outcome.status == "completed"
    assert outcome.output is not None
    assert outcome.output.model_dump() == {
        "available": False,
        "projects": [],
        "message": (
            "Project listing is unavailable: the project workspace catalog is a later phase."
        ),
    }


def test_calculator_accepts_basic_math_and_rejects_code_or_unbounded_operations() -> None:
    assert _evaluate_calculator("(3 + 5) * 2 / 4") == 4
    for expression in (
        "__import__('os').system('id')",
        "open('/etc/passwd').read()",
        "2 ** 13",
        "10 ** 100",
    ):
        with pytest.raises(ValueError):
            _evaluate_calculator(expression)
    registry = create_tool_registry()
    with pytest.raises(ToolRequestError):
        registry.prepare("calculator", '{"expression":"2","extra":true}')


def test_workspace_read_is_scoped_and_blocks_traversal_symlinks_and_credentials(
    tmp_path: Path,
) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "notes.txt").write_text("safe notes", encoding="utf-8")
    outside = tmp_path / "outside.txt"
    outside.write_text("private", encoding="utf-8")
    (root / "linked.txt").symlink_to(outside)
    (root / "secret.txt").write_text("api_key=supersecretvalue", encoding="utf-8")
    registry = create_tool_registry()
    context = ToolContext((_workspace(root),), ProjectCatalog())

    good = registry.prepare("workspace_read_file", '{"workspace_id":"docs","path":"notes.txt"}')
    result = asyncio.run(registry.dispatch(good, context))
    assert result.status == "completed"
    assert result.output is not None
    assert result.output.model_dump()["content"] == "safe notes"

    for path in ("../outside.txt", "linked.txt", "secret.txt", "~/.ssh/id_rsa", "/etc/passwd"):
        prepared = registry.prepare(
            "workspace_read_file",
            {"workspace_id": "docs", "path": path},
        )
        denied = asyncio.run(registry.dispatch(prepared, context))
        assert denied.status == "failed"
        assert denied.output is None

    unauthorized = registry.prepare(
        "workspace_read_file", {"workspace_id": "other", "path": "notes.txt"}
    )
    assert asyncio.run(registry.dispatch(unauthorized, context)).status == "denied"


def test_workspace_create_requires_approval_and_never_overwrites(tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    context = ToolContext((_workspace(root, permissions={"read", "write"}),), ProjectCatalog())
    registry = create_tool_registry()
    prepared = registry.prepare(
        "workspace_create_file",
        {"workspace_id": "docs", "path": "new.md", "content": "hello"},
    )
    assert asyncio.run(registry.dispatch(prepared, context)).status == "approval_required"
    grant = ApprovalGrant(str(uuid4()), prepared.definition.name, prepared.action_hash)
    created = asyncio.run(registry.dispatch(prepared, context, approval=grant))
    assert created.status == "completed"
    assert (root / "new.md").read_text(encoding="utf-8") == "hello"
    assert asyncio.run(registry.dispatch(prepared, context, approval=grant)).status == "failed"

    changed = registry.prepare(
        "workspace_create_file",
        {"workspace_id": "docs", "path": "new.md", "content": "overwrite"},
    )
    assert asyncio.run(registry.dispatch(changed, context, approval=grant)).status == "denied"
    assert (root / "new.md").read_text(encoding="utf-8") == "hello"


def test_approval_is_expiring_exact_action_and_single_use(database) -> None:
    database.migrate()
    registry = create_tool_registry()
    prepared = registry.prepare(
        "workspace_create_file", {"workspace_id": "docs", "path": "new.txt", "content": "a"}
    )
    changed = registry.prepare(
        "workspace_create_file", {"workspace_id": "docs", "path": "new.txt", "content": "b"}
    )
    with database.session_factory() as session:
        service = ApprovalService(session, ttl_seconds=30)
        record = service.request(prepared, "Create new file new.txt in Docs")
        assert service.decide(record.id, approve=True).status == "approved"
        assert service.consume(changed, record.id) is None
        grant = service.consume(prepared, record.id)
        assert grant is not None
        assert grant.action_hash == prepared.action_hash
        assert service.consume(prepared, record.id) is None


def test_expired_approval_cannot_be_decided_or_consumed(database) -> None:
    database.migrate()
    prepared = create_tool_registry().prepare(
        "workspace_create_file",
        {"workspace_id": "docs", "path": "expired.txt", "content": "x"},
    )
    with database.session_factory() as session:
        service = ApprovalService(session, ttl_seconds=30)
        record = service.request(prepared, "Create a limited file")
        record.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        session.commit()
        assert service.decide(record.id, approve=True).status == "expired"
        assert service.consume(prepared, record.id) is None


def test_audit_records_store_no_raw_arguments_or_results(database) -> None:
    database.migrate()
    prepared = create_tool_registry().prepare("calculator", {"expression": "2+2"})
    with database.session_factory() as session:
        record_tool_outcome(
            session,
            prepared,
            ToolOutcome("completed", output=CalculatorOutput(value=4, expression="2+2")),
        )
        row = session.scalar(select(ToolAuditRecord))
        assert row is not None
        assert row.action_hash == prepared.action_hash
        assert "2+2" not in row.summary
        assert row.outcome == "completed"


def test_unknown_tool_and_invalid_schemas_fail_closed() -> None:
    registry = create_tool_registry()
    with pytest.raises(ToolRequestError, match="not registered"):
        registry.prepare("run_shell", "{}")
    with pytest.raises(ToolRequestError):
        registry.prepare(
            "workspace_create_file", {"workspace_id": "../../etc", "path": "bad.py", "content": "x"}
        )


def test_dispatch_enforces_execution_timeout_and_output_validation() -> None:
    class Input(BaseModel):
        model_config = ConfigDict(extra="forbid")

    class Output(BaseModel):
        model_config = ConfigDict(extra="forbid")
        ok: bool

    def slow(_input: BaseModel, _context: ToolContext) -> BaseModel:
        import time

        time.sleep(0.1)
        return Output(ok=True)

    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="slow_tool",
            description="slow",
            input_model=Input,
            output_model=Output,
            risk=ToolRisk.READ_ONLY,
            permission_requirements=(),
            timeout_seconds=0.01,
            handler=slow,
            summarize=lambda _input, _context: "slow action",
        )
    )
    prepared = registry.prepare("slow_tool", "{}")
    result = asyncio.run(registry.dispatch(prepared, ToolContext((), ProjectCatalog())))
    assert result.status == "failed"
    assert result.code == "tool_timeout"
