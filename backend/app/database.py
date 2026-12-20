"""SQLite engine/session setup and startup migration support."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session, sessionmaker

_MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"
_ALEMBIC_INI = _MIGRATIONS_DIR.parent / "alembic.ini"


class Database:
    """Own a single local SQLite engine and its session factory."""

    def __init__(self, database_url: str | URL, *, data_dir: Path | None = None) -> None:
        url = make_url(database_url) if isinstance(database_url, str) else database_url
        if url.get_backend_name() != "sqlite" or url.drivername not in {
            "sqlite",
            "sqlite+pysqlite",
        }:
            raise ValueError("JARVIS persistence only supports SQLite with the built-in driver")
        if url.query:
            raise ValueError("SQLite URI options are not accepted for the application database")
        if url.database in (None, "", ":memory:") or url.database.startswith("file:"):
            raise ValueError("A file-backed SQLite database path is required")
        candidate_path = Path(url.database).expanduser()
        if candidate_path.is_symlink():
            raise ValueError("The SQLite database file cannot be a symbolic link")
        db_path = candidate_path.resolve()
        url = url.set(database=str(db_path))

        self.url = url
        self.data_dir = data_dir.expanduser().resolve() if data_dir else None
        connect_args: dict[str, Any] = {"check_same_thread": False, "timeout": 5.0}
        self.engine: Engine = create_engine(
            url,
            connect_args=connect_args,
            pool_pre_ping=True,
        )
        event.listen(self.engine, "connect", self._configure_sqlite_connection)
        self.session_factory = sessionmaker(
            bind=self.engine,
            class_=Session,
            autoflush=False,
            expire_on_commit=False,
        )

    @classmethod
    def for_data_dir(cls, data_dir: Path) -> Database:
        """Construct a database at the single application-owned SQLite file."""
        resolved_dir = data_dir.expanduser().resolve()
        path = resolved_dir / "jarvis.sqlite3"
        return cls(URL.create("sqlite+pysqlite", database=str(path)), data_dir=resolved_dir)

    @classmethod
    def for_path(cls, path: Path) -> Database:
        """Construct a database at an explicit path (primarily for isolated tests)."""
        expanded_path = path.expanduser()
        if expanded_path.is_symlink():
            raise ValueError("The SQLite database file cannot be a symbolic link")
        resolved_path = expanded_path.resolve()
        return cls(
            URL.create("sqlite+pysqlite", database=str(resolved_path)),
            data_dir=resolved_path.parent,
        )

    @staticmethod
    def _configure_sqlite_connection(dbapi_connection: Any, _: Any) -> None:
        """Enable foreign keys and bounded lock waits on every pooled connection."""
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

    def migrate(self) -> None:
        """Apply committed Alembic revisions to the configured local database."""
        database_file = self.url.database
        if database_file is None:
            raise ValueError("A local SQLite database path is required")
        Path(database_file).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        config = Config(str(_ALEMBIC_INI))
        config.set_main_option("script_location", str(_MIGRATIONS_DIR))
        with self.engine.connect() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        self._set_private_file_permissions()

    def _set_private_file_permissions(self) -> None:
        """Best-effort owner-only permissions for the database on POSIX systems."""
        database_file = self.url.database
        if os.name == "posix" and database_file and database_file != ":memory:":
            try:
                Path(database_file).chmod(0o600)
            except OSError:
                # Startup should not fail on filesystems that do not support chmod.
                pass

    def dispose(self) -> None:
        """Close pooled connections; a later session can reconnect as needed."""
        self.engine.dispose()
