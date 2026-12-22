from __future__ import annotations

import os
import sqlite3
import stat
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from app.backup import prepare_backup
from app.database import Database
from app.models import ApplicationSettings, Base, Conversation
from app.services import (
    ConversationService,
    CredentialLikeValueError,
    UnsafeMessageError,
)
from app.sqlalchemy_repositories import (
    SqlAlchemyConversationRepository,
    SqlAlchemyMessageRepository,
)
from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session


def conversation_service(session: Session) -> ConversationService:
    return ConversationService(
        session,
        SqlAlchemyConversationRepository(session),
        SqlAlchemyMessageRepository(session),
    )


def test_migration_initializes_empty_database_and_seeds_safe_settings(database: Database) -> None:
    database_path = Path(database.url.database)
    assert not database_path.exists()

    database.migrate()

    assert database_path.is_file()
    assert set(inspect(database.engine).get_table_names()) == {
        "alembic_version",
        "application_settings",
        "agent_runs",
        "agent_tasks",
        "conversations",
        "messages",
        "task_checkpoints",
        "task_events",
        "task_step_dependencies",
        "task_steps",
        "tool_approvals",
        "tool_audit_records",
        "usage_policy",
        "model_profiles",
        "model_prices",
        "usage_records",
        "memory_entries",
        "knowledge_documents",
        "knowledge_chunks",
        "conversation_summaries",
        "creative_artifacts",
        "creative_media_jobs",
    }
    with database.engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        assert connection.exec_driver_sql("PRAGMA busy_timeout").scalar_one() == 5000
    if os.name == "posix":
        assert stat.S_IMODE(database_path.stat().st_mode) == 0o600

    with database.session_factory() as session:
        settings = session.get(ApplicationSettings, 1)
        assert settings is not None
        assert settings.theme == "system"
        assert settings.confirm_before_delete is True


def test_database_contains_expected_foreign_key_and_indexes(database: Database) -> None:
    database.migrate()
    inspector = inspect(database.engine)

    assert inspector.get_foreign_keys("messages")[0]["options"]["ondelete"] == "CASCADE"
    assert {item["name"] for item in inspector.get_indexes("messages")} == {
        "ix_messages_conversation_created_id"
    }
    assert {item["name"] for item in inspector.get_indexes("conversations")} == {
        "ix_conversations_updated_at_id"
    }
    assert Base.metadata.tables["messages"].c.conversation_id.foreign_keys


def test_conversation_and_messages_survive_database_reconnection(
    database: Database,
) -> None:
    database.migrate()
    with database.session_factory() as session:
        conversation = conversation_service(session).create_conversation("Persistent notes")
        conversation_id = conversation.id
        conversation_service(session).add_message(
            UUID(conversation_id),
            role="user",
            content="stored before simulated restart",
        )
        settings = session.get(ApplicationSettings, 1)
        assert settings is not None
        settings.theme = "dark"
        session.commit()

    db_path = Path(database.url.database)
    database.dispose()
    reopened = Database.for_path(db_path)
    try:
        reopened.migrate()
        with reopened.session_factory() as session:
            service = conversation_service(session)
            loaded = service.get_conversation(UUID(conversation_id))
            messages, has_more = service.list_messages(UUID(conversation_id), 10, 0)
            persisted_settings = session.get(ApplicationSettings, 1)
        assert loaded.title == "Persistent notes"
        assert [item.content for item in messages] == ["stored before simulated restart"]
        assert has_more is False
        assert persisted_settings is not None and persisted_settings.theme == "dark"
    finally:
        reopened.dispose()


def test_service_layer_also_rejects_credentials_before_persistence(database: Database) -> None:
    database.migrate()
    with database.session_factory() as session:
        service = conversation_service(session)
        with pytest.raises(CredentialLikeValueError):
            service.create_conversation("api_key=sk-12345678901234567890")
        conversation = service.create_conversation("safe title")
        with pytest.raises(UnsafeMessageError):
            service.add_message(
                UUID(conversation.id),
                role="user",
                content="Bearer abcdefghijklmnopqrstuvwxyz",
            )
        messages, _ = service.list_messages(UUID(conversation.id), 10, 0)

    assert messages == []


def test_settings_and_conversation_transactions_rollback_on_failure(database: Database) -> None:
    database.migrate()
    conversation_id = str(uuid4())
    with database.session_factory() as session:
        with pytest.raises(RuntimeError, match="abort test transaction"):
            with session.begin():
                session.add(Conversation(id=conversation_id, title="must roll back"))
                session.flush()
                raise RuntimeError("abort test transaction")

        assert session.scalar(select(func.count()).select_from(Conversation)) == 0
        session.rollback()

        with pytest.raises(RuntimeError, match="abort settings transaction"):
            with session.begin():
                settings = session.get(ApplicationSettings, 1)
                assert settings is not None
                settings.theme = "dark"
                session.flush()
                raise RuntimeError("abort settings transaction")

        assert session.get(ApplicationSettings, 1).theme == "system"


def test_backup_preparation_is_atomic_local_and_contains_committed_data(
    database: Database,
    tmp_path: Path,
) -> None:
    database.migrate()
    with database.session_factory() as session:
        conversation_service(session).create_conversation("backup me")

    backup = prepare_backup(database)
    assert backup.is_file()
    assert backup.parent == (tmp_path / "backups").resolve()
    if os.name == "posix":
        assert stat.S_IMODE(backup.stat().st_mode) == 0o600
    with sqlite3.connect(backup) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert connection.execute("SELECT title FROM conversations").fetchone() == ("backup me",)


def test_database_rejects_non_sqlite_urls() -> None:
    with pytest.raises(ValueError, match="only supports SQLite"):
        Database("postgresql://user:password@localhost/database")


def test_database_rejects_symbolic_link_paths(tmp_path: Path) -> None:
    actual_file = tmp_path / "outside.sqlite3"
    actual_file.touch()
    link = tmp_path / "jarvis.sqlite3"
    try:
        link.symlink_to(actual_file)
    except OSError:
        pytest.skip("The current platform does not allow temporary symbolic links")

    with pytest.raises(ValueError, match="symbolic link"):
        Database.for_path(link)
