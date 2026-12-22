"""Application lifespan resource cleanup tests."""

from pathlib import Path

import app.main as main
import pytest
from app.config import Settings
from fastapi.testclient import TestClient


@pytest.mark.parametrize("failure_point", ["migrate", "catalog", "recover"])
def test_database_disposed_when_startup_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, failure_point: str
) -> None:
    events: list[str] = []

    class FakeDatabase:
        def migrate(self) -> None:
            events.append("migrate")
            if failure_point == "migrate":
                raise OSError("private database path")

        def dispose(self) -> None:
            events.append("dispose")

    class FakeRuntime:
        def __init__(self, database: FakeDatabase, settings: Settings) -> None:
            del database, settings

        async def recover(self) -> None:
            events.append("recover")
            if failure_point == "recover":
                raise RuntimeError("recovery failed")

        async def shutdown(self) -> None:
            events.append("shutdown")

    def ensure_catalog(database: FakeDatabase, settings: Settings) -> None:
        del database, settings
        events.append("catalog")
        if failure_point == "catalog":
            raise OSError("private catalog details")

    monkeypatch.setattr(main, "AgentRuntime", FakeRuntime)
    monkeypatch.setattr(main, "ensure_cost_catalog", ensure_catalog)
    app = main.create_app(
        Settings(environment="test", data_dir=tmp_path),  # type: ignore[arg-type]
        FakeDatabase(),  # type: ignore[arg-type]
    )

    with pytest.raises(RuntimeError):
        with TestClient(app):
            pass

    assert events[-1] == "dispose"
    assert ("shutdown" in events) == (failure_point == "recover")
