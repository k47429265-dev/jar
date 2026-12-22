"""Tests for explicit generated-file approval and stale-base protection."""

import hashlib
from pathlib import Path

import pytest
from app.config import Settings
from app.projects import ProjectError, ProjectService


def project_service(tmp_path: Path) -> ProjectService:
    return ProjectService(Settings(data_dir=tmp_path / "data"))


def test_apply_generated_files_writes_only_approved_targets(tmp_path: Path) -> None:
    service = project_service(tmp_path)
    project = service.create("Existing app")
    service.write_file(project["id"], "source/keep.py", "keep = True\n")

    result = service.apply_generated_files(
        project["id"],
        [{"path": "source/new.py", "content": "new = True\n", "base_sha256": None}],
    )

    assert [item["path"] for item in result] == ["source/new.py"]
    assert service.read_file(project["id"], "source/keep.py")["content"] == "keep = True\n"


def test_apply_generated_files_rejects_stale_existing_content_before_any_write(
    tmp_path: Path,
) -> None:
    service = project_service(tmp_path)
    project = service.create("Existing app")
    service.write_file(project["id"], "source/app.py", "original = True\n")

    with pytest.raises(ProjectError, match="changed after generation"):
        service.apply_generated_files(
            project["id"],
            [
                {"path": "source/new.py", "content": "new = True\n", "base_sha256": None},
                {
                    "path": "source/app.py",
                    "content": "modified = True\n",
                    "base_sha256": hashlib.sha256(b"stale base").hexdigest(),
                },
            ],
        )

    with pytest.raises(ProjectError, match="not found"):
        service.read_file(project["id"], "source/new.py")
    assert service.read_file(project["id"], "source/app.py")["content"] == "original = True\n"
