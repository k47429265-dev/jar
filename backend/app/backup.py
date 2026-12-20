"""Consistent local SQLite backup preparation via SQLite's online backup API."""

from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from app.config import Settings
from app.database import Database


class BackupError(Exception):
    """A safe, user-facing backup preparation failure."""


def prepare_backup(database: Database) -> Path:
    """Write an atomic, private backup under the configured app-data directory.

    This creates a consistent SQLite copy, including committed WAL content. It does not
    provide encryption, remote storage, retention, restore automation, or a verified
    disaster-recovery process.
    """
    source = database.url.database
    if not source or source == ":memory:" or source.startswith("file:"):
        raise BackupError("A file-backed local database is required for backup") from None
    source_path = Path(source).resolve()
    if not source_path.is_file():
        raise BackupError("The local database does not exist yet") from None

    data_root = (database.data_dir or source_path.parent).resolve()
    backup_dir = data_root / "backups"
    try:
        backup_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        resolved_backup_dir = backup_dir.resolve()
        if not resolved_backup_dir.is_relative_to(data_root):
            raise BackupError(
                "The backup directory must remain inside the application data directory"
            )
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        target = resolved_backup_dir / f"jarvis-{stamp}-{uuid4().hex[:8]}.sqlite3"
        handle = tempfile.NamedTemporaryFile(
            dir=resolved_backup_dir,
            prefix=".jarvis-backup-",
            suffix=".tmp",
            delete=False,
        )
        temporary = Path(handle.name)
        handle.close()
        try:
            source_uri = f"file:{quote(str(source_path))}?mode=ro"
            with closing(sqlite3.connect(source_uri, uri=True, timeout=5.0)) as source_connection:
                with closing(sqlite3.connect(temporary, timeout=5.0)) as backup_connection:
                    source_connection.backup(backup_connection)
                    backup_connection.commit()
                    result = backup_connection.execute("PRAGMA integrity_check").fetchone()
                    if result != ("ok",):
                        raise BackupError(
                            "The prepared database backup did not pass its integrity check"
                        )
            if os.name == "posix":
                temporary.chmod(0o600)
            os.replace(temporary, target)
            return target
        finally:
            temporary.unlink(missing_ok=True)
    except BackupError:
        raise
    except (OSError, sqlite3.Error) as exc:
        raise BackupError("The local database backup could not be prepared") from exc


def main() -> int:
    """CLI entry point: create a private backup for the configured local database."""
    settings = Settings()
    database = Database.for_data_dir(settings.data_dir)
    try:
        path = prepare_backup(database)
    except BackupError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"Backup prepared: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
