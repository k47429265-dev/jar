from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from app.config import Settings
from app.projects import ProjectError, ProjectService
from fastapi.testclient import TestClient


def service(
    tmp_path: Path, *, file_limit: int = 2048, archive_limit: int = 25_000_000
) -> ProjectService:
    return ProjectService(
        Settings(
            data_dir=tmp_path / "app-data",
            project_max_file_bytes=file_limit,
            project_max_archive_bytes=archive_limit,
        )
    )


def make_zip(entries: list[tuple[str, bytes]]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries:
            archive.writestr(name, data)
    return output.getvalue()


def test_project_workspaces_are_isolated_and_have_specified_layout(tmp_path: Path) -> None:
    projects = service(tmp_path)
    first = projects.create("Alpha", "first project")
    second = projects.create("Beta")
    assert first["id"] != second["id"]
    assert {p.name for p in (projects.root / first["id"]).iterdir()} == {
        "source",
        "tests",
        "documentation",
        "snapshots",
        "artifacts",
        "project.json",
        "project_summary.md",
    }
    projects.write_file(first["id"], "source/main.py", "print('alpha')\n")
    assert projects.read_file(first["id"], "source/main.py")["content"] == "print('alpha')\n"
    with pytest.raises(ProjectError, match="not found"):
        projects.read_file(second["id"], "source/main.py")


def test_paths_sensitive_files_and_large_writes_are_rejected(tmp_path: Path) -> None:
    projects = service(tmp_path, file_limit=1024)
    project = projects.create("Safe")
    for path in (
        "../outside.py",
        "/source/main.py",
        "source/../main.py",
        "source/.env",
        "source/private.pem",
        "artifacts/output.py",
        "source/CON.py",
        "source/a\\..\\escape.py",
        "source//main.py",
    ):
        with pytest.raises(ProjectError):
            projects.write_file(project["id"], path, "not allowed")
    with pytest.raises(ProjectError, match="credentials"):
        projects.write_file(project["id"], "source/config.py", "api_key = 'sk-example'")
    with pytest.raises(ProjectError, match="limit"):
        projects.write_file(project["id"], "source/big.py", "x" * 1025)


def test_project_symlinks_are_rejected(tmp_path: Path) -> None:
    projects = service(tmp_path)
    project = projects.create("Links")
    outside = tmp_path / "outside.py"
    outside.write_text("secret")
    (projects.root / project["id"] / "source" / "link.py").symlink_to(outside)
    with pytest.raises(ProjectError, match="Symbolic links"):
        projects.read_file(project["id"], "source/link.py")
    with pytest.raises(ProjectError, match="Symbolic links"):
        projects.write_file(project["id"], "source/link.py", "overwrite")
    metadata = projects.root / project["id"] / "project.json"
    metadata.unlink()
    metadata.symlink_to(outside)
    with pytest.raises(ProjectError, match="metadata"):
        projects.get(project["id"])


def test_tree_reports_large_files_and_search_is_project_scoped(tmp_path: Path) -> None:
    projects = service(tmp_path, file_limit=1024)
    one, two = projects.create("One"), projects.create("Two")
    (projects.root / one["id"] / "source" / "legacy.txt").write_text("x" * 1030)
    projects.write_file(two["id"], "source/other.txt", "needle elsewhere")
    tree = projects.tree(one["id"])
    source = next(entry for entry in tree["entries"] if entry["name"] == "source")
    large = next(item for item in source["children"] if item["name"] == "legacy.txt")
    assert large["too_large"] is True
    assert projects.search(one["id"], "needle") == []
    assert projects.search(two["id"], "needle")[0]["path"] == "source/other.txt"
    with pytest.raises(ProjectError, match="configured"):
        projects.read_file(one["id"], "source/legacy.txt")


def test_snapshots_restore_changes_and_compare_files(tmp_path: Path) -> None:
    projects = service(tmp_path)
    project = projects.create("Snapshots")
    projects.write_file(project["id"], "source/app.py", "before\n")
    snapshot = projects.create_snapshot(project["id"], "Baseline")
    projects.write_file(project["id"], "source/app.py", "after\n")
    projects.write_file(project["id"], "source/extra.py", "temporary\n")
    diff = projects.compare(project["id"], "source/app.py", "proposed\n")["diff"]
    assert "-after" in diff and "+proposed" in diff
    restored = projects.restore_snapshot(project["id"], snapshot["id"])
    assert projects.read_file(project["id"], "source/app.py")["content"] == "before\n"
    assert not (projects.root / project["id"] / "source" / "extra.py").exists()
    assert restored["rollback_snapshot_id"]
    assert len(projects.list_snapshots(project["id"])) == 2


def test_export_is_selected_project_only_and_omits_control_metadata(tmp_path: Path) -> None:
    projects = service(tmp_path)
    selected, other = projects.create("Selected"), projects.create("Other")
    projects.write_file(selected["id"], "source/app.py", "print('selected')\n")
    projects.write_file(other["id"], "source/other.py", "print('other')\n")
    projects.create_snapshot(selected["id"], "internal")
    selected_root = projects.root / selected["id"] / "source"
    (selected_root / "leak.txt").write_text("api_key = 'sensitive'\n")
    (selected_root / ".env").write_text("SECRET=value\n")
    with zipfile.ZipFile(io.BytesIO(projects.export_zip(selected["id"]))) as archive:
        names = set(archive.namelist())
    assert "source/app.py" in names and "project_summary.md" in names
    assert "project.json" not in names
    assert not any(
        any(excluded in name for excluded in ("other.py", "leak.txt", ".env"))
        or name.startswith(("snapshots/", "artifacts/"))
        for name in names
    )


def test_import_validates_archive_and_assigns_new_identity(tmp_path: Path) -> None:
    projects = service(tmp_path)
    imported = projects.import_zip(
        "Imported", "from zip", make_zip([("source/main.py", b"print(1)\n")])
    )
    assert imported["id"]
    assert projects.read_file(imported["id"], "source/main.py")["content"] == "print(1)\n"
    assert projects.get(imported["id"])["description"] == "from zip"


@pytest.mark.parametrize(
    "entry",
    [
        ("../escape.py", b"bad"),
        ("source/../../escape.py", b"bad"),
        ("project.json", b"{}"),
        ("source/.env", b"SECRET=x"),
        ("source/private.pem", b"key"),
    ],
)
def test_import_rejects_unsafe_or_unrelated_entries(
    tmp_path: Path, entry: tuple[str, bytes]
) -> None:
    projects = service(tmp_path)
    with pytest.raises(ProjectError):
        projects.import_zip("Bad", "", make_zip([entry]))
    assert projects.list_projects() == []


def test_import_rejects_symlinks_unsafe_directories_oversize_and_corrupt_zip(
    tmp_path: Path,
) -> None:
    projects = service(tmp_path, file_limit=1024)
    symlink_zip = io.BytesIO()
    with zipfile.ZipFile(symlink_zip, "w") as archive:
        info = zipfile.ZipInfo("source/link.py")
        info.create_system = 3
        info.external_attr = 0o120777 << 16
        archive.writestr(info, "../../outside")
    with pytest.raises(ProjectError, match="Symbolic links"):
        projects.import_zip("Bad", "", symlink_zip.getvalue())
    with pytest.raises(ProjectError, match="unsafe directory"):
        projects.import_zip("Bad", "", make_zip([("../", b"")]))
    with pytest.raises(ProjectError, match="file limit"):
        projects.import_zip("Big", "", make_zip([("source/big.txt", b"x" * 1025)]))
    with pytest.raises(ProjectError, match="valid ZIP"):
        projects.import_zip("Corrupt", "", b"not a zip")
    assert projects.list_projects() == []


def test_import_enforces_expanded_archive_size_limit(tmp_path: Path) -> None:
    projects = service(tmp_path, file_limit=10_240, archive_limit=10_240)
    archive_data = make_zip([("source/one.txt", b"a" * 6000), ("source/two.txt", b"b" * 6000)])
    with pytest.raises(ProjectError, match="expanded archive"):
        projects.import_zip("Too large", "", archive_data)
    assert projects.list_projects() == []


def test_project_api_create_edit_list_export_and_reject_unsafe_import(client: TestClient) -> None:
    created = client.post("/api/v1/projects", json={"name": "API project", "description": "local"})
    assert created.status_code == 201
    project_id = created.json()["id"]
    write = client.put(
        f"/api/v1/projects/{project_id}/files",
        params={"path": "source/app.py"},
        json={"content": "print('ok')\n"},
    )
    assert write.status_code == 200
    read = client.get(f"/api/v1/projects/{project_id}/files", params={"path": "source/app.py"})
    assert read.json()["content"] == "print('ok')\n"
    assert any(item["id"] == project_id for item in client.get("/api/v1/projects").json()["items"])
    assert (
        client.get(f"/api/v1/projects/{project_id}/export").headers["content-type"]
        == "application/zip"
    )
    bad_archive = client.post(
        "/api/v1/projects/import?name=Unsafe",
        content=make_zip([("../outside.py", b"bad")]),
        headers={"content-type": "application/zip"},
    )
    assert bad_archive.status_code == 400
