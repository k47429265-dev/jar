"""Validated environment-backed settings for the local API."""

from __future__ import annotations

import ipaddress
import os
import sys
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_ORIGINS = ["http://127.0.0.1:5173", "http://localhost:5173"]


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
    openai_model: str = "gpt-6-luna"
    openai_models: list[str] = Field(default_factory=lambda: ["gpt-6-luna"])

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
