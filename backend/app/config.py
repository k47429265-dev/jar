"""Validated environment-backed settings for the local API."""

from __future__ import annotations

import ipaddress
import os
import sys
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_ORIGINS = ["http://127.0.0.1:5173", "http://localhost:5173"]
_DEFAULT_TOOLS = [
    "current_datetime",
    "calculator",
    "project_list",
    "workspace_list",
    "workspace_read_file",
    "workspace_create_file",
]


class ApprovedWorkspace(BaseModel):
    """One explicitly configured filesystem boundary; never model-controlled."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")
    name: str = Field(min_length=1, max_length=80)
    path: Path
    permissions: set[Literal["read", "write"]] = Field(default_factory=lambda: {"read"})

    @field_validator("path")
    @classmethod
    def require_existing_absolute_directory(cls, value: Path) -> Path:
        expanded = value.expanduser()
        if not expanded.is_absolute() or expanded.is_symlink() or not expanded.is_dir():
            raise ValueError(
                "Approved workspace must be an existing absolute non-symlink directory"
            )
        return expanded.resolve(strict=True)


def default_data_dir() -> Path:
    """Return the standard per-user local application data directory."""
    if sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return root / "JARVIS"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "JARVIS"
    xdg_data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    if not xdg_data_home.is_absolute():
        xdg_data_home = Path.home() / ".local" / "share"
    return xdg_data_home / "jarvis"


class Settings(BaseSettings):
    """Application settings; local development defaults require no secrets."""

    model_config = SettingsConfigDict(
        env_prefix="JARVIS_",
        env_file=_REPOSITORY_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"] = "INFO"
    allowed_origins: list[str] = Field(default_factory=lambda: list(_DEFAULT_ORIGINS))
    data_dir: Path = Field(default_factory=default_data_dir)
    openai_api_key: SecretStr | None = Field(default=None, validation_alias="OPENAI_API_KEY")
    tavily_api_key: SecretStr | None = None
    openai_model: str = "gpt-6-luna"
    openai_models: list[str] = Field(default_factory=lambda: ["gpt-6-luna", "gpt-6.1-terra"])
    gemini_api_key: SecretStr | None = Field(default=None, validation_alias="GEMINI_API_KEY")
    gemini_models: list[str] = Field(default_factory=lambda: ["gemini-3.6-flash"])
    gemini_paid_billing_confirmed: bool = Field(
        default=False, validation_alias="JARVIS_GEMINI_PAID_BILLING_CONFIRMED"
    )
    approved_workspaces: list[ApprovedWorkspace] = Field(default_factory=list)
    enabled_tools: list[str] = Field(default_factory=lambda: list(_DEFAULT_TOOLS))
    tool_approval_ttl_seconds: int = Field(default=300, ge=30, le=1800)
    project_max_file_bytes: int = Field(default=262_144, ge=1_024, le=10_485_760)
    project_max_archive_bytes: int = Field(default=25_000_000, ge=10_240, le=100_000_000)
    sandbox_enabled: bool = Field(default=False)
    sandbox_provider: Literal["e2b"] | None = None
    e2b_api_key: SecretStr | None = Field(default=None, validation_alias="E2B_API_KEY")
    sandbox_preview_enabled: bool = Field(default=False)
    sandbox_max_run_usd: float = Field(default=0.0, ge=0.0, le=10.0)
    image_generation_enabled: bool = Field(default=False)
    image_model: Literal["gpt-image-2.6-flare", "gpt-image-2.6-sunburst"] = "gpt-image-2.6-flare"
    creative_max_artifact_bytes: int = Field(default=20_000_000, ge=100_000, le=50_000_000)
    debug_max_attempts: int = Field(default=3, ge=1, le=5)

    @property
    def database_path(self) -> Path:
        """Resolved SQLite file under the configured app-data directory."""
        return self.data_dir.expanduser().resolve() / "jarvis.sqlite3"

    @field_validator("openai_models")
    @classmethod
    def validate_openai_models(cls, models: list[str]) -> list[str]:
        normalized = list(dict.fromkeys(model.strip() for model in models if model.strip()))
        if not normalized or any(len(model) > 120 for model in normalized):
            raise ValueError("At least one valid OpenAI model identifier is required")
        return normalized

    @field_validator("gemini_models")
    @classmethod
    def validate_gemini_models(cls, models: list[str]) -> list[str]:
        normalized = list(dict.fromkeys(model.strip() for model in models if model.strip()))
        if not normalized or any(len(model) > 120 for model in normalized):
            raise ValueError("At least one valid Gemini model identifier is required")
        return normalized

    @field_validator("approved_workspaces")
    @classmethod
    def require_unique_workspaces(
        cls, workspaces: list[ApprovedWorkspace]
    ) -> list[ApprovedWorkspace]:
        ids = [workspace.id for workspace in workspaces]
        paths = [str(workspace.path) for workspace in workspaces]
        if len(ids) != len(set(ids)) or len(paths) != len(set(paths)):
            raise ValueError("Approved workspace identifiers and paths must be unique")
        if len(workspaces) > 32:
            raise ValueError("At most 32 approved workspaces may be configured")
        return workspaces

    @field_validator("enabled_tools")
    @classmethod
    def validate_enabled_tools(cls, names: list[str]) -> list[str]:
        normalized = list(dict.fromkeys(name.strip() for name in names if name.strip()))
        if any(len(name) > 64 for name in normalized):
            raise ValueError("Tool identifiers must not exceed 64 characters")
        return normalized

    @field_validator("data_dir")
    @classmethod
    def require_private_absolute_data_dir(cls, value: Path) -> Path:
        expanded = value.expanduser()
        if not expanded.is_absolute():
            raise ValueError("The application data directory must be absolute")
        directory = expanded.resolve()
        if directory == _REPOSITORY_ROOT or _REPOSITORY_ROOT in directory.parents:
            raise ValueError(
                "The application data directory must remain outside the source repository"
            )
        return directory

    @field_validator("allowed_origins")
    @classmethod
    def require_local_http_origins(cls, origins: list[str]) -> list[str]:
        """Prevent wildcard and non-loopback CORS origins in the local foundation."""
        validated: list[str] = []
        for origin in origins:
            parsed = urlsplit(origin)
            hostname = parsed.hostname
            if (
                parsed.scheme != "http"
                or not hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("CORS origins must be plain HTTP loopback origins")

            is_localhost = hostname.lower() == "localhost"
            try:
                is_loopback_ip = ipaddress.ip_address(hostname).is_loopback
            except ValueError:
                is_loopback_ip = False
            if not (is_localhost or is_loopback_ip):
                raise ValueError("CORS origins must use localhost or a loopback IP address")
            validated.append(origin)

        return validated
