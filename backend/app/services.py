"""Application use cases over repository and transaction interfaces."""

from __future__ import annotations

from contextlib import AbstractContextManager
from typing import Protocol
from uuid import UUID

from app.models import ApplicationSettings, Conversation, Message
from app.repositories import ConversationRepository, MessageRepository, SettingsRepository
from app.schemas import contains_credential_like_value


class TransactionManager(Protocol):
    """Minimal unit-of-work contract required for atomic application changes."""

    def begin(self) -> AbstractContextManager[object]: ...


class ConversationNotFoundError(Exception):
    """Requested conversation does not exist."""


class SettingsUnavailableError(Exception):
    """The initial settings row is unavailable; migrations may be incomplete."""


class UnsafeMessageError(Exception):
    """A message is invalid and must not be persisted."""


class CredentialLikeValueError(Exception):
    """A conversation value resembles a credential and must not be persisted."""


class UnsupportedSettingError(Exception):
    """A setting outside the safe, explicitly supported preference list was requested."""


class ConversationServiceInterface(Protocol):
    """Use-case interface for conversation metadata and message history."""

    def create_conversation(self, title: str) -> Conversation: ...

    def list_conversations(self, limit: int, offset: int) -> tuple[list[Conversation], bool]: ...

    def get_conversation(self, conversation_id: UUID) -> Conversation: ...

    def rename_conversation(self, conversation_id: UUID, title: str) -> Conversation: ...

    def delete_conversation(self, conversation_id: UUID) -> None: ...

    def add_message(self, conversation_id: UUID, *, role: str, content: str) -> Message: ...

    def add_assistant_response(
        self,
        conversation_id: UUID,
        *,
        content: str,
        model_id: str,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> Message: ...

    def list_messages(
        self, conversation_id: UUID, limit: int, offset: int
    ) -> tuple[list[Message], bool]: ...

    def list_recent_messages(self, conversation_id: UUID, limit: int) -> list[Message]: ...


class SettingsServiceInterface(Protocol):
    """Use-case interface for safe application preferences."""

    def get_settings(self) -> ApplicationSettings: ...

    def update_settings(self, values: dict[str, object]) -> ApplicationSettings: ...


class ConversationService:
    """Transactional conversation and message application operations."""

    def __init__(
        self,
        unit_of_work: TransactionManager,
        conversations: ConversationRepository,
        messages: MessageRepository,
    ) -> None:
        self.unit_of_work = unit_of_work
        self.conversations = conversations
        self.messages = messages

    def create_conversation(self, title: str) -> Conversation:
        normalized = title.strip()
        if not normalized or len(normalized) > 120:
            raise ValueError("Conversation title is invalid")
        if contains_credential_like_value(normalized):
            raise CredentialLikeValueError from None
        with self.unit_of_work.begin():
            conversation = self.conversations.add(normalized)
        return conversation

    def list_conversations(self, limit: int, offset: int) -> tuple[list[Conversation], bool]:
        with self.unit_of_work.begin():
            return self.conversations.list_page(limit, offset)

    def get_conversation(self, conversation_id: UUID) -> Conversation:
        with self.unit_of_work.begin():
            conversation = self.conversations.get(conversation_id)
            if conversation is None:
                raise ConversationNotFoundError from None
            return conversation

    def rename_conversation(self, conversation_id: UUID, title: str) -> Conversation:
        normalized = title.strip()
        if not normalized or len(normalized) > 120:
            raise ValueError("Conversation title is invalid")
        if contains_credential_like_value(normalized):
            raise CredentialLikeValueError from None
        with self.unit_of_work.begin():
            conversation = self.conversations.get(conversation_id)
            if conversation is None:
                raise ConversationNotFoundError from None
            self.conversations.rename(conversation, normalized)
        return conversation

    def delete_conversation(self, conversation_id: UUID) -> None:
        with self.unit_of_work.begin():
            conversation = self.conversations.get(conversation_id)
            if conversation is None:
                raise ConversationNotFoundError from None
            self.conversations.delete(conversation)

    def add_message(self, conversation_id: UUID, *, role: str, content: str) -> Message:
        normalized = content.strip()
        if role not in {"user", "assistant"} or not normalized:
            raise UnsafeMessageError from None
        if contains_credential_like_value(normalized):
            raise UnsafeMessageError from None
        with self.unit_of_work.begin():
            conversation = self.conversations.get(conversation_id)
            if conversation is None:
                raise ConversationNotFoundError from None
            message = self.messages.add(conversation, role=role, content=normalized)
        return message

    def add_assistant_response(
        self,
        conversation_id: UUID,
        *,
        content: str,
        model_id: str,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> Message:
        normalized = content.strip()
        if not normalized or contains_credential_like_value(normalized):
            raise UnsafeMessageError from None
        with self.unit_of_work.begin():
            conversation = self.conversations.get(conversation_id)
            if conversation is None:
                raise ConversationNotFoundError from None
            return self.messages.add(
                conversation,
                role="assistant",
                content=normalized,
                model_id=model_id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )

    def list_messages(
        self, conversation_id: UUID, limit: int, offset: int
    ) -> tuple[list[Message], bool]:
        with self.unit_of_work.begin():
            if self.conversations.get(conversation_id) is None:
                raise ConversationNotFoundError from None
            return self.messages.list_page(conversation_id, limit, offset)

    def list_recent_messages(self, conversation_id: UUID, limit: int) -> list[Message]:
        if limit < 1 or limit > 100:
            raise ValueError("Recent message limit is outside the supported range")
        with self.unit_of_work.begin():
            if self.conversations.get(conversation_id) is None:
                raise ConversationNotFoundError from None
            return self.messages.list_recent(conversation_id, limit)


class SettingsService:
    """Transactional reads/updates for the non-secret settings whitelist."""

    _ALLOWED_FIELDS = frozenset({"theme", "confirm_before_delete"})

    def __init__(
        self,
        unit_of_work: TransactionManager,
        repository: SettingsRepository,
    ) -> None:
        self.unit_of_work = unit_of_work
        self.repository = repository

    def get_settings(self) -> ApplicationSettings:
        with self.unit_of_work.begin():
            settings = self.repository.get()
            if settings is None:
                raise SettingsUnavailableError from None
            return settings

    def update_settings(self, values: dict[str, object]) -> ApplicationSettings:
        if not values or not values.keys() <= self._ALLOWED_FIELDS:
            raise UnsupportedSettingError from None
        if any(value is None for value in values.values()):
            raise UnsupportedSettingError from None
        if "theme" in values and values["theme"] not in {"system", "light", "dark"}:
            raise UnsupportedSettingError from None
        if "confirm_before_delete" in values and not isinstance(
            values["confirm_before_delete"], bool
        ):
            raise UnsupportedSettingError from None
        with self.unit_of_work.begin():
            settings = self.repository.get()
            if settings is None:
                raise SettingsUnavailableError from None
            self.repository.update(settings, values)
        return settings
