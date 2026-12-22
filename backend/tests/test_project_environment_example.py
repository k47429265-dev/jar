"""Environment-example validation preserves placeholders without accepting real secrets."""

from pathlib import Path

import pytest
from app.config import Settings
from app.projects import ProjectError, ProjectService


def test_environment_example_accepts_nonsecret_values_and_obvious_placeholders(
    tmp_path: Path,
) -> None:
    service = ProjectService(Settings(data_dir=tmp_path / "data"))
    project = service.create("Env example")
    content = "APP_ENV=development\nPORT=8000\nAPI_KEY=your-api-key-here\n"

    service.write_file(project["id"], "documentation/environment.example", content)

    assert (
        service.read_file(project["id"], "documentation/environment.example")["content"] == content
    )


def test_environment_example_rejects_actual_secret_values_and_non_assignments(
    tmp_path: Path,
) -> None:
    service = ProjectService(Settings(data_dir=tmp_path / "data"))
    project = service.create("Unsafe env example")

    with pytest.raises(ProjectError, match="placeholders"):
        service.write_file(
            project["id"],
            "documentation/environment.example",
            "API_KEY=sk-live-secret-value\n",
        )
    with pytest.raises(ProjectError, match="assignments"):
        service.write_file(
            project["id"],
            "documentation/environment.example",
            "Run this command\n",
        )
