"""Typed local tool contracts, registry, permissions, and bounded first-party tools."""

from __future__ import annotations

import ast
import asyncio
import hashlib
import inspect
import json
import logging
import math
import os
import re
import stat
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.config import ApprovedWorkspace
from app.schemas import contains_credential_like_value

logger = logging.getLogger("jarvis.tools")

MAX_ARGUMENT_BYTES = 40_000
MAX_FILE_READ_BYTES = 65_536
MAX_FILE_CREATE_BYTES = 32_768
_ALLOWED_TEXT_EXTENSIONS = frozenset(
    {
        ".txt",
        ".md",
        ".json",
        ".yaml",
        ".yml",
        ".toml",
        ".csv",
        ".py",
        ".js",
        ".jsx",
        ".ts",
        ".tsx",
        ".html",
        ".css",
        ".xml",
        ".sql",
        ".go",
        ".rs",
        ".java",
        ".c",
        ".h",
        ".cpp",
        ".hpp",
        ".log",
    }
)
_WORKSPACE_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_SAFE_PATH_COMPONENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,119}$")
_WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)


class StrictInput(BaseModel):
    """Reject extra fields and coercive input conversion at tool boundaries."""

    model_config = ConfigDict(extra="forbid", strict=True)


class ToolRisk(StrEnum):
    """Stable risk labels persisted in the operational log."""

    READ_ONLY = "read_only"
    LIMITED_WRITE = "limited_local_write"
    CONSEQUENTIAL = "consequential"


RiskLabel = Literal["read_only", "limited_local_write", "consequential"]
ToolHandler = Callable[[BaseModel, "ToolContext"], BaseModel | Awaitable[BaseModel]]
SummaryHandler = Callable[[BaseModel, "ToolContext"], str]


class ToolRequestError(Exception):
    """Safe, stable error for an invalid or unavailable model tool request."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ProviderToolDefinition:
    """OpenAI Responses function schema; no handler or implementation details."""

    name: str
    description: str
    parameters: dict[str, object]


@dataclass(frozen=True)
class ProjectListing:
    """Result returned by the project catalog abstraction."""

    available: bool
    projects: tuple[dict[str, str], ...] = ()
    message: str | None = None


class ProjectCatalog:
    """Project metadata supplied by the trusted application workspace service."""

    def __init__(self, projects: Sequence[Mapping[str, str]] = ()) -> None:
        self._projects = tuple(dict(project) for project in projects)

    def list_projects(self) -> ProjectListing:
        return ProjectListing(available=True, projects=self._projects)


@dataclass(frozen=True)
class ToolContext:
    """Trusted execution context composed by the backend, never supplied by the model."""

    workspaces: tuple[ApprovedWorkspace, ...]
    project_catalog: ProjectCatalog

    def workspace(self, workspace_id: str) -> ApprovedWorkspace | None:
        return next(
            (workspace for workspace in self.workspaces if workspace.id == workspace_id), None
        )


@dataclass(frozen=True)
class ToolDefinition:
    """Complete typed description of one allowlisted tool and its handler."""

    name: str
    description: str
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    risk: RiskLabel
    permission_requirements: tuple[str, ...]
    timeout_seconds: float
    handler: ToolHandler
    summarize: SummaryHandler
    enabled: bool = True


@dataclass(frozen=True)
class PreparedToolCall:
    """Validated and canonicalized action, ready for policy evaluation."""

    definition: ToolDefinition
    parsed_input: BaseModel
    arguments_json: str
    action_hash: str
    summary: str


@dataclass(frozen=True)
class ApprovalGrant:
    """Single-operation authorization minted only by the persisted approval service."""

    approval_id: str
    tool_name: str
    action_hash: str


@dataclass(frozen=True)
class PermissionDecision:
    """Backend policy decision, independent of any model-provided text."""

    allowed: bool
    requires_approval: bool
    message: str


@dataclass(frozen=True)
class ToolOutcome:
    """Sanitized result from dispatch; raw exception details never escape."""

    status: Literal["completed", "approval_required", "denied", "failed"]
    output: BaseModel | None = None
    output_json: str | None = None
    code: str | None = None
    message: str | None = None
    audit_summary: str = ""


class PermissionEngine:
    """Enforce required scopes and force user approval for non-read-only risks."""

    def authorize(self, prepared: PreparedToolCall, context: ToolContext) -> PermissionDecision:
        values = prepared.parsed_input.model_dump(mode="python")
        for requirement in prepared.definition.permission_requirements:
            if requirement in {"workspace.read", "workspace.write"}:
                workspace_id = values.get("workspace_id")
                workspace = (
                    context.workspace(workspace_id) if isinstance(workspace_id, str) else None
                )
                level = requirement.split(".", 1)[1]
                if workspace is None or level not in workspace.permissions:
                    return PermissionDecision(
                        allowed=False,
                        requires_approval=False,
                        message="The requested workspace is not approved for this operation.",
                    )
            else:
                return PermissionDecision(
                    allowed=False,
                    requires_approval=False,
                    message="The tool requires a permission that is not configured.",
                )
        requires_approval = prepared.definition.risk in {
            ToolRisk.LIMITED_WRITE,
            ToolRisk.CONSEQUENTIAL,
        }
        return PermissionDecision(True, requires_approval, "Authorized by local policy.")


class ToolRegistry:
    """Central allowlist for discovery, schema validation, authorization, and execution."""

    def __init__(
        self,
        *,
        permission_engine: PermissionEngine | None = None,
        enabled_names: Sequence[str] | None = None,
    ) -> None:
        self._tools: dict[str, ToolDefinition] = {}
        self.permission_engine = permission_engine or PermissionEngine()
        self._enabled_names = set(enabled_names) if enabled_names is not None else None

    def register(self, definition: ToolDefinition) -> None:
        """Register one tool, rejecting malformed or duplicate names."""
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,63}", definition.name):
            raise ValueError("Tool names must be stable lowercase identifiers")
        if definition.name in self._tools:
            raise ValueError("Tool name is already registered")
        if definition.timeout_seconds <= 0 or definition.timeout_seconds > 30:
            raise ValueError("Tool timeout must be positive and no more than 30 seconds")
        self._tools[definition.name] = definition

    def get(self, name: str) -> ToolDefinition | None:
        """Return a registered definition, or None for unknown names."""
        return self._tools.get(name)

    def is_enabled(self, name: str) -> bool:
        """Check registry state and the configured application allowlist."""
        definition = self._tools.get(name)
        return bool(
            definition
            and definition.enabled
            and (self._enabled_names is None or name in self._enabled_names)
        )

    def discover(self) -> list[ToolDefinition]:
        """List only enabled definitions in deterministic name order."""
        return [self._tools[name] for name in sorted(self._tools) if self.is_enabled(name)]

    def provider_definitions(self, context: ToolContext) -> list[ProviderToolDefinition]:
        """Return strict JSON-schema function definitions for tools currently in scope."""
        definitions: list[ProviderToolDefinition] = []
        for tool in self.discover():
            if any(req.startswith("workspace.") for req in tool.permission_requirements):
                requirement = tool.permission_requirements[0].split(".", 1)[1]
                if not any(
                    requirement in workspace.permissions for workspace in context.workspaces
                ):
                    continue
            schema = tool.input_model.model_json_schema()
            schema.pop("title", None)
            definitions.append(ProviderToolDefinition(tool.name, tool.description, schema))
        return definitions

    def prepare(self, name: str, raw_arguments: str | Mapping[str, object]) -> PreparedToolCall:
        """Parse and Pydantic-validate a model request before policy or execution."""
        definition = self._tools.get(name)
        if definition is None:
            raise ToolRequestError("unknown_tool", "The requested tool is not registered.")
        if not self.is_enabled(name):
            raise ToolRequestError("tool_unavailable", "The requested tool is not enabled.")
        if isinstance(raw_arguments, str):
            if len(raw_arguments.encode("utf-8", errors="replace")) > MAX_ARGUMENT_BYTES:
                raise ToolRequestError("invalid_arguments", "Tool arguments exceed the size limit.")
            try:
                values = json.loads(raw_arguments)
            except (json.JSONDecodeError, UnicodeError):
                raise ToolRequestError(
                    "invalid_arguments", "Tool arguments must be valid JSON."
                ) from None
        else:
            values = dict(raw_arguments)
        if not isinstance(values, dict):
            raise ToolRequestError("invalid_arguments", "Tool arguments must be a JSON object.")
        try:
            parsed = definition.input_model.model_validate(values)
        except ValidationError:
            raise ToolRequestError(
                "invalid_arguments", "Tool arguments did not match the required schema."
            ) from None
        canonical = json.dumps(
            parsed.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        digest = hashlib.sha256(f"{name}\n{canonical}".encode()).hexdigest()
        return PreparedToolCall(
            definition=definition,
            parsed_input=parsed,
            arguments_json=canonical,
            action_hash=digest,
            summary=definition.summarize(parsed, ToolContext((), ProjectCatalog())),
        )

    async def dispatch(
        self,
        prepared: PreparedToolCall,
        context: ToolContext,
        *,
        approval: ApprovalGrant | None = None,
    ) -> ToolOutcome:
        """Authorize and invoke one validated tool; approval grants bind name and hash."""
        decision = self.permission_engine.authorize(prepared, context)
        if not decision.allowed:
            return ToolOutcome("denied", code="permission_denied", message=decision.message)
        if decision.requires_approval:
            if approval is None:
                return ToolOutcome(
                    "approval_required",
                    code="approval_required",
                    message="This local change requires your approval.",
                )
            if (
                approval.tool_name != prepared.definition.name
                or approval.action_hash != prepared.action_hash
            ):
                return ToolOutcome(
                    "denied",
                    code="approval_mismatch",
                    message="The approval does not match this exact tool action.",
                )
        elif approval is not None:
            return ToolOutcome(
                "denied",
                code="approval_mismatch",
                message="This approval cannot authorize a different tool action.",
            )

        try:
            if inspect.iscoroutinefunction(prepared.definition.handler):
                result = await asyncio.wait_for(
                    prepared.definition.handler(prepared.parsed_input, context),
                    timeout=prepared.definition.timeout_seconds,
                )
            else:
                result = await asyncio.wait_for(
                    asyncio.to_thread(prepared.definition.handler, prepared.parsed_input, context),
                    timeout=prepared.definition.timeout_seconds,
                )
            validated_output = prepared.definition.output_model.model_validate(result)
            output_json = json.dumps(
                validated_output.model_dump(mode="json"),
                ensure_ascii=False,
                separators=(",", ":"),
            )
            if contains_credential_like_value(output_json):
                return ToolOutcome(
                    "failed",
                    code="unsafe_tool_result",
                    message="The tool result was withheld because it may contain sensitive data.",
                    audit_summary=(
                        f"{prepared.definition.name} returned a sensitive-looking result."
                    ),
                )
            return ToolOutcome(
                "completed",
                output=validated_output,
                output_json=output_json,
                audit_summary=f"{prepared.definition.name} completed successfully.",
            )
        except TimeoutError:
            return ToolOutcome(
                "failed",
                code="tool_timeout",
                message="The tool exceeded its execution time limit.",
                audit_summary=f"{prepared.definition.name} timed out.",
            )
        except Exception as exc:
            logger.warning("tool execution failed (%s)", type(exc).__name__)
            return ToolOutcome(
                "failed",
                code="tool_execution_failed",
                message="The tool could not complete this operation.",
                audit_summary=f"{prepared.definition.name} failed safely.",
            )


def _empty_schema(name: str) -> type[BaseModel]:
    return type(name, (StrictInput,), {"__module__": __name__})


class CalculatorInput(StrictInput):
    expression: str = Field(min_length=1, max_length=256)


class CalculatorOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    value: float
    expression: str


class DateTimeOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    iso_datetime: str
    timezone: str
    utc_offset: str


class ProjectListOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    available: bool
    projects: list[dict[str, str]]
    message: str | None


class WorkspaceListOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    workspaces: list[dict[str, object]]


class WorkspaceFileInput(StrictInput):
    workspace_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$", max_length=64)
    path: str = Field(min_length=1, max_length=512)


class WorkspaceReadOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    workspace_id: str
    path: str
    content: str
    bytes_read: int


class WorkspaceCreateInput(WorkspaceFileInput):
    content: str = Field(max_length=MAX_FILE_CREATE_BYTES)


class WorkspaceCreateOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    workspace_id: str
    path: str
    created: bool
    bytes_written: int


def _workspace_and_path(
    context: ToolContext, workspace_id: str, relative_path: str, permission: str
) -> tuple[ApprovedWorkspace, tuple[str, ...]]:
    workspace = context.workspace(workspace_id)
    if workspace is None or permission not in workspace.permissions:
        raise PermissionError("Workspace scope is not approved")
    if "\\" in relative_path or "\x00" in relative_path:
        raise ValueError("Path syntax is not supported")
    pure = PurePosixPath(relative_path)
    windows = PureWindowsPath(relative_path)
    raw_parts = relative_path.split("/")
    if (
        pure.is_absolute()
        or windows.is_absolute()
        or windows.drive
        or any(part in {"", ".", ".."} for part in raw_parts)
        or not pure.parts
        or any(part.startswith(".") for part in pure.parts)
    ):
        raise ValueError("Path must remain a visible relative path inside the workspace")
    if any(
        not _SAFE_PATH_COMPONENT.fullmatch(part)
        or part.endswith((".", " "))
        or part.split(".", 1)[0].upper() in _WINDOWS_RESERVED_NAMES
        for part in pure.parts
    ):
        raise ValueError("Path contains an unsafe file or directory name")
    suffix = Path(pure.name).suffix.lower()
    if suffix not in _ALLOWED_TEXT_EXTENSIONS:
        raise ValueError("This file extension is not permitted")
    return workspace, tuple(pure.parts)


def _open_relative(root: Path, parts: tuple[str, ...], flags: int, mode: int = 0o600) -> int:
    """Open beneath root using dir-fd/no-follow primitives; fail closed elsewhere."""
    if os.name != "posix" or os.open not in os.supports_dir_fd or not hasattr(os, "O_NOFOLLOW"):
        raise OSError("Safe relative file operations are unavailable on this platform")
    directory_flag = getattr(os, "O_DIRECTORY", 0)
    nofollow_flag = os.O_NOFOLLOW
    descriptor = os.open(root, os.O_RDONLY | directory_flag | nofollow_flag)
    try:
        for component in parts[:-1]:
            next_descriptor = os.open(
                component,
                os.O_RDONLY | directory_flag | nofollow_flag,
                dir_fd=descriptor,
            )
            os.close(descriptor)
            descriptor = next_descriptor
        return os.open(parts[-1], flags | nofollow_flag, mode, dir_fd=descriptor)
    finally:
        os.close(descriptor)


def _workspace_list(_input: BaseModel, context: ToolContext) -> WorkspaceListOutput:
    return WorkspaceListOutput(
        workspaces=[
            {
                "id": workspace.id,
                "name": workspace.name,
                "permissions": sorted(workspace.permissions),
            }
            for workspace in context.workspaces
        ]
    )


def _project_list(_input: BaseModel, context: ToolContext) -> ProjectListOutput:
    listing = context.project_catalog.list_projects()
    return ProjectListOutput(
        available=listing.available,
        projects=[dict(project) for project in listing.projects],
        message=listing.message,
    )


def _current_datetime(_input: BaseModel, _context: ToolContext) -> DateTimeOutput:
    current = datetime.now().astimezone()
    offset = current.strftime("%z")
    timezone = current.tzname() or "local"
    return DateTimeOutput(
        iso_datetime=current.isoformat(),
        timezone=timezone,
        utc_offset=f"{offset[:3]}:{offset[3:]}" if len(offset) == 5 else offset,
    )


def _evaluate_calculator(expression: str) -> float:
    if len(expression) > 256:
        raise ValueError("Expression is too long")
    try:
        root = ast.parse(expression, mode="eval")
    except (SyntaxError, ValueError):
        raise ValueError("Expression is not valid arithmetic") from None
    if sum(1 for _ in ast.walk(root)) > 64:
        raise ValueError("Expression is too complex")

    def visit(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in {int, float}:
            value = float(node.value)
            if not math.isfinite(value) or abs(value) > 1e12:
                raise ValueError("Numeric literal is outside the supported range")
            return value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = visit(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp):
            left = visit(node.left)
            right = visit(node.right)
            if isinstance(node.op, ast.Add):
                result = left + right
            elif isinstance(node.op, ast.Sub):
                result = left - right
            elif isinstance(node.op, ast.Mult):
                result = left * right
            elif isinstance(node.op, ast.Div):
                result = left / right
            elif isinstance(node.op, ast.FloorDiv):
                result = left // right
            elif isinstance(node.op, ast.Mod):
                result = left % right
            elif isinstance(node.op, ast.Pow):
                if abs(right) > 12:
                    raise ValueError("Exponent exceeds the supported limit")
                result = left**right
            else:
                raise ValueError("Operator is not permitted")
            if not math.isfinite(result) or abs(result) > 1e100:
                raise ValueError("Result is outside the supported range")
            return float(result)
        raise ValueError("Only basic arithmetic operators are supported")

    return visit(root)


def _calculator(input_model: BaseModel, _context: ToolContext) -> CalculatorOutput:
    values = input_model.model_dump()
    expression = values["expression"]
    try:
        result = _evaluate_calculator(expression)
    except (ValueError, ZeroDivisionError, OverflowError):
        raise ValueError("The calculator could not evaluate this expression safely") from None
    return CalculatorOutput(value=result, expression=expression)


def _read_workspace_file(input_model: BaseModel, context: ToolContext) -> WorkspaceReadOutput:
    values = input_model.model_dump()
    workspace, parts = _workspace_and_path(context, values["workspace_id"], values["path"], "read")
    descriptor = _open_relative(workspace.path, parts, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Only regular files may be read")
        if info.st_size > MAX_FILE_READ_BYTES:
            raise ValueError("File exceeds the maximum readable size")
        chunks: list[bytes] = []
        remaining = MAX_FILE_READ_BYTES + 1
        while remaining > 0:
            chunk = os.read(descriptor, min(8192, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        raw = b"".join(chunks)
    finally:
        os.close(descriptor)
    if len(raw) > MAX_FILE_READ_BYTES:
        raise ValueError("File exceeds the maximum readable size")
    try:
        content = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise ValueError("Only UTF-8 text files can be read") from None
    if contains_credential_like_value(content):
        raise ValueError("File content appears to contain a credential and was not returned")
    return WorkspaceReadOutput(
        workspace_id=workspace.id,
        path="/".join(parts),
        content=content,
        bytes_read=len(raw),
    )


def _create_workspace_file(input_model: BaseModel, context: ToolContext) -> WorkspaceCreateOutput:
    values = input_model.model_dump()
    workspace, parts = _workspace_and_path(context, values["workspace_id"], values["path"], "write")
    content = values["content"]
    encoded = content.encode("utf-8")
    if len(encoded) > MAX_FILE_CREATE_BYTES or "\x00" in content:
        raise ValueError("File content exceeds the safe text limits")
    if contains_credential_like_value(content):
        raise ValueError("Credential-like content cannot be written by a tool")
    descriptor = _open_relative(
        workspace.path,
        parts,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
        mode=0o600,
    )
    try:
        written = 0
        while written < len(encoded):
            count = os.write(descriptor, encoded[written:])
            if count <= 0:
                raise OSError("The new file could not be completed")
            written += count
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    return WorkspaceCreateOutput(
        workspace_id=workspace.id,
        path="/".join(parts),
        created=True,
        bytes_written=len(encoded),
    )


def _summary_fixed(label: str) -> SummaryHandler:
    return lambda _input, _context: label


def _summary_calculation(input_model: BaseModel, _context: ToolContext) -> str:
    return f"Calculate {input_model.model_dump()['expression']}"


def _summary_workspace(input_model: BaseModel, context: ToolContext, action: str) -> str:
    values = input_model.model_dump()
    workspace = context.workspace(values["workspace_id"])
    name = workspace.name if workspace else "unknown workspace"
    return f"{action} {values['path']} in {name}"


def _summary_read(input_model: BaseModel, context: ToolContext) -> str:
    return _summary_workspace(input_model, context, "Read")


def _summary_create(input_model: BaseModel, context: ToolContext) -> str:
    return _summary_workspace(input_model, context, "Create new file")


def create_tool_registry(enabled_names: Sequence[str] | None = None) -> ToolRegistry:
    """Build the Phase 05 first-party allowlist with typed schemas and handlers."""
    registry = ToolRegistry(enabled_names=enabled_names)
    registry.register(
        ToolDefinition(
            name="current_datetime",
            description="Get the current local date, time, timezone name and UTC offset.",
            input_model=_empty_schema("CurrentDateTimeInput"),
            output_model=DateTimeOutput,
            risk=ToolRisk.READ_ONLY,
            permission_requirements=(),
            timeout_seconds=2.0,
            handler=_current_datetime,
            summarize=_summary_fixed("Read the current system date and time."),
        )
    )
    registry.register(
        ToolDefinition(
            name="calculator",
            description=(
                "Evaluate basic arithmetic using +, -, *, /, //, %, and bounded exponentiation."
            ),
            input_model=CalculatorInput,
            output_model=CalculatorOutput,
            risk=ToolRisk.READ_ONLY,
            permission_requirements=(),
            timeout_seconds=2.0,
            handler=_calculator,
            summarize=_summary_calculation,
        )
    )
    registry.register(
        ToolDefinition(
            name="project_list",
            description=(
                "List managed local project identifiers and names from the application catalog."
            ),
            input_model=_empty_schema("ProjectListInput"),
            output_model=ProjectListOutput,
            risk=ToolRisk.READ_ONLY,
            permission_requirements=(),
            timeout_seconds=2.0,
            handler=_project_list,
            summarize=_summary_fixed("List managed projects from the local catalog."),
        )
    )
    registry.register(
        ToolDefinition(
            name="workspace_list",
            description=("List explicitly approved workspace IDs, names, and read/write scopes."),
            input_model=_empty_schema("WorkspaceListInput"),
            output_model=WorkspaceListOutput,
            risk=ToolRisk.READ_ONLY,
            permission_requirements=(),
            timeout_seconds=2.0,
            handler=_workspace_list,
            summarize=_summary_fixed("List approved workspace scopes."),
        )
    )
    registry.register(
        ToolDefinition(
            name="workspace_read_file",
            description=(
                "Read a small UTF-8 text file within an explicitly approved readable workspace."
            ),
            input_model=WorkspaceFileInput,
            output_model=WorkspaceReadOutput,
            risk=ToolRisk.READ_ONLY,
            permission_requirements=("workspace.read",),
            timeout_seconds=3.0,
            handler=_read_workspace_file,
            summarize=_summary_read,
        )
    )
    registry.register(
        ToolDefinition(
            name="workspace_create_file",
            description=(
                "Create a small text file in an approved writable workspace; never overwrite."
            ),
            input_model=WorkspaceCreateInput,
            output_model=WorkspaceCreateOutput,
            risk=ToolRisk.LIMITED_WRITE,
            permission_requirements=("workspace.write",),
            timeout_seconds=5.0,
            handler=_create_workspace_file,
            summarize=_summary_create,
        )
    )
    return registry
