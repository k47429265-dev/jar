"""Repository contracts consumed by the application services."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from app.models import ApplicationSettings, Conversation, Message


class ConversationRepository(Protocol):
    """Persistence operations for conversation metadata."""

    def add(self, title: str) -> Conversation: ...

    def get(self, conversation_id: UUID) -> Conversation | None: ...

    def list_page(self, limit: int, offset: int) -> tuple[list[Conversation], bool]: ...

    def rename(self, conversation: Conversation, title: str) -> Conversation: ...

    def delete(self, conversation: Conversation) -> None: ...


class MessageRepository(Protocol):
    """Persistence operations for chronological message records."""

    def add(
        self,
        conversation: Conversation,
        *,
        role: str,
        content: str,
        model_id: str | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> Message: ...

    def list_page(
        self, conversation_id: UUID, limit: int, offset: int
    ) -> tuple[list[Message], bool]: ...

    def list_recent(self, conversation_id: UUID, limit: int) -> list[Message]: ...


class SettingsRepository(Protocol):
    """Persistence operations for the singleton safe-settings record."""

    def get(self) -> ApplicationSettings | None: ...

    def update(
        self, settings: ApplicationSettings, values: dict[str, object]
    ) -> ApplicationSettings: ...
