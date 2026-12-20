"""SQLAlchemy-backed repository implementations."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models import ApplicationSettings, Conversation, Message


class SqlAlchemyConversationRepository:
    """SQLAlchemy implementation for conversation records."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, title: str) -> Conversation:
        conversation = Conversation(id=str(uuid4()), title=title)
        self.session.add(conversation)
        self.session.flush()
        return conversation

    def get(self, conversation_id: UUID) -> Conversation | None:
        return self.session.get(Conversation, str(conversation_id))

    def list_page(self, limit: int, offset: int) -> tuple[list[Conversation], bool]:
        rows = list(
            self.session.scalars(
                select(Conversation)
                .order_by(desc(Conversation.updated_at), desc(Conversation.id))
                .offset(offset)
                .limit(limit + 1)
            )
        )
        return rows[:limit], len(rows) > limit

    def rename(self, conversation: Conversation, title: str) -> Conversation:
        conversation.title = title
        conversation.updated_at = datetime.now(UTC)
        self.session.flush()
        return conversation

    def delete(self, conversation: Conversation) -> None:
        self.session.delete(conversation)
        self.session.flush()


class SqlAlchemyMessageRepository:
    """SQLAlchemy implementation for message records and ordered paging."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def add(
        self,
        conversation: Conversation,
        *,
        role: str,
        content: str,
        model_id: str | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> Message:
        message = Message(
            id=str(uuid4()),
            conversation_id=conversation.id,
            role=role,
            content=content,
            model_id=model_id,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
        conversation.updated_at = datetime.now(UTC)
        self.session.add(message)
        self.session.flush()
        return message

    def list_page(
        self, conversation_id: UUID, limit: int, offset: int
    ) -> tuple[list[Message], bool]:
        rows = list(
            self.session.scalars(
                select(Message)
                .where(Message.conversation_id == str(conversation_id))
                .order_by(Message.created_at, Message.id)
                .offset(offset)
                .limit(limit + 1)
            )
        )
        return rows[:limit], len(rows) > limit

    def list_recent(self, conversation_id: UUID, limit: int) -> list[Message]:
        """Return the newest bounded context in chronological display order."""
        newest_first = list(
            self.session.scalars(
                select(Message)
                .where(Message.conversation_id == str(conversation_id))
                .order_by(desc(Message.created_at), desc(Message.id))
                .limit(limit)
            )
        )
        return list(reversed(newest_first))


class SqlAlchemySettingsRepository:
    """SQLAlchemy implementation for safe application settings."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self) -> ApplicationSettings | None:
        return self.session.get(ApplicationSettings, 1)

    def update(
        self, settings: ApplicationSettings, values: dict[str, object]
    ) -> ApplicationSettings:
        for field, value in values.items():
            setattr(settings, field, value)
        settings.updated_at = datetime.now(UTC)
        self.session.flush()
        return settings
