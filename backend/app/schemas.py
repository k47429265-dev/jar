"""Pydantic request/response contracts for the local API."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_CREDENTIAL_ASSIGNMENT = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|password|authorization)"
    r"\b\s*[:=]\s*(?:bearer\s+)?(?:\"[^\"]+\"|'[^']+'|[^\s,;]+)"
)
_CREDENTIAL_TOKENS = (
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]{8,}={0,2}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"),
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
)


def contains_credential_like_value(value: str) -> bool:
    """Detect common pasted credentials before they enter ordinary conversation storage."""
    if _CREDENTIAL_ASSIGNMENT.search(value):
        return True
    return any(pattern.search(value) for pattern in _CREDENTIAL_TOKENS)


class HealthResponse(BaseModel):
    """Minimal backend readiness response."""

    status: Literal["ok"]


class ConversationCreate(BaseModel):
    """Create a named conversation, defaulting to the neutral initial title."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(default="New conversation", min_length=1, max_length=120)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        title = value.strip()
        if not title:
            raise ValueError("Title cannot be empty")
        if contains_credential_like_value(title):
            raise ValueError("Credential-like values cannot be stored in conversation titles")
        return title


class ConversationUpdate(BaseModel):
    """Rename a conversation."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=120)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        title = value.strip()
        if not title:
            raise ValueError("Title cannot be empty")
        if contains_credential_like_value(title):
            raise ValueError("Credential-like values cannot be stored in conversation titles")
        return title


class ConversationRead(BaseModel):
    """Conversation metadata returned by list and detail routes."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationPage(BaseModel):
    """Offset-paginated conversations in most-recently-updated order."""

    items: list[ConversationRead]
    limit: int
    offset: int
    has_more: bool


class MessageCreate(BaseModel):
    """Persist text explicitly supplied to the local API; no model is invoked."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"] = "user"
    content: str = Field(min_length=1, max_length=20_000)

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        content = value.strip()
        if not content:
            raise ValueError("Message content cannot be empty")
        if contains_credential_like_value(content):
            raise ValueError("Credential-like values cannot be stored in conversation messages")
        return content


class MessageRead(BaseModel):
    """Persisted message data."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime
    model_id: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


class ChatRequest(BaseModel):
    """Normalized request to stream one provider-generated assistant response."""

    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=20_000)
    model_id: str = Field(min_length=1, max_length=120)
    private_mode: bool = False
    project_id: str | None = Field(default=None, max_length=64)

    @field_validator("content")
    @classmethod
    def validate_chat_content(cls, value: str) -> str:
        content = value.strip()
        if not content:
            raise ValueError("Message content cannot be empty")
        if contains_credential_like_value(content):
            raise ValueError("Credential-like values cannot be submitted to chat")
        return content


class ChatModelRead(BaseModel):
    """Safe catalog entry with supported capabilities and a provider privacy notice."""

    id: str
    provider: str
    label: str
    capabilities: list[str]
    configured: bool
    privacy_class: str
    privacy_notice: str


class ChatConfigurationRead(BaseModel):
    """Provider readiness, local budget state, and model override choices."""

    configured: bool
    provider: str
    models: list[ChatModelRead]
    default_model_id: str
    budget_configured: bool
    fallback_enabled: bool


class MessagePage(BaseModel):
    """Offset-paginated messages in chronological order."""

    items: list[MessageRead]
    limit: int
    offset: int
    has_more: bool


class SettingsRead(BaseModel):
    """Safe, non-secret application preferences."""

    model_config = ConfigDict(from_attributes=True)

    theme: Literal["system", "light", "dark"]
    confirm_before_delete: bool
    updated_at: datetime


class SettingsUpdate(BaseModel):
    """Partial update for the explicitly whitelisted non-secret preferences."""

    model_config = ConfigDict(extra="forbid")

    theme: Literal["system", "light", "dark"] | None = None
    confirm_before_delete: bool | None = None

    @field_validator("theme", "confirm_before_delete", mode="before")
    @classmethod
    def reject_null_values(cls, value: object) -> object:
        if value is None:
            raise ValueError("A supported setting value is required")
        return value

    @model_validator(mode="after")
    def require_a_setting(self) -> SettingsUpdate:
        if not self.model_fields_set:
            raise ValueError("At least one supported setting must be provided")
        return self
