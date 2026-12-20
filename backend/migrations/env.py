"""Alembic migration environment for the application-owned SQLite database."""

from __future__ import annotations

from logging.config import fileConfig
from typing import Any

from alembic import context
from app.config import Settings
from app.models import Base
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import URL, Connection

config = context.config
if config.config_file_name is not None and config.get_section("loggers"):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _sqlite_url() -> URL:
    settings = Settings()
    path = settings.database_path
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    return URL.create("sqlite+pysqlite", database=str(path))


def _configure_connection(dbapi_connection: Any, _: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


def run_migrations_offline() -> None:
    """Generate SQL without opening a database connection."""
    context.configure(
        url=str(_sqlite_url()),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _run_with_connection(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=True,
        compare_type=True,
        transaction_per_migration=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run revisions on a supplied connection or the configured SQLite file."""
    supplied_connection = config.attributes.get("connection")
    if supplied_connection is not None:
        _run_with_connection(supplied_connection)
        return

    database_url = _sqlite_url()
    engine: Engine = create_engine(database_url, connect_args={"timeout": 5.0})
    event.listen(engine, "connect", _configure_connection)
    try:
        with engine.connect() as connection:
            _run_with_connection(connection)
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
