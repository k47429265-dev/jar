"""Isolated database and API fixtures for the persistence suite."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from app.config import Settings
from app.database import Database
from app.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    database = Database.for_path(tmp_path / "jarvis.sqlite3")
    try:
        yield database
    finally:
        database.dispose()


@pytest.fixture
def client(database: Database) -> Iterator[TestClient]:
    settings = Settings(
        environment="test",
        log_level="WARNING",
        allowed_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        data_dir=database.data_dir,
    )
    with TestClient(create_app(settings, database)) as test_client:
        yield test_client
