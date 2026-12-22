"""Creative renderer, asynchronous job, storage and API acceptance tests."""

from __future__ import annotations

import asyncio
import io
import time
import zipfile

import pytest
from app.config import Settings
from app.creative import (
    CreativeError,
    CreativeStudioService,
    RenderedAsset,
    render_chart,
    render_diagram,
    render_docx,
    render_markdown,
    render_pdf,
    render_poster,
    render_pptx,
    render_xlsx,
)
from app.database import Database
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pypdf import PdfReader


def test_document_presentation_spreadsheet_and_pdf_outputs_are_parseable() -> None:
    content = {"sections": [{"heading": "Summary", "text": "A short report.", "level": 1}]}
    docx = render_docx("Quarterly report", content)
    pptx = render_pptx(
        "Quarterly report",
        {
            "slides": [
                {"title": "Summary", "subtitle": "Q4"},
                {"title": "Results", "bullets": ["A", "B"]},
            ]
        },
    )
    xlsx = render_xlsx(
        "Quarterly report",
        {"sheets": [{"name": "Data", "headers": ["Region", "Value"], "rows": [["East", 42]]}]},
    )
    pdf = render_pdf("Quarterly report", content)

    with zipfile.ZipFile(io.BytesIO(docx.data)) as archive:
        assert "word/document.xml" in archive.namelist()
    with zipfile.ZipFile(io.BytesIO(pptx.data)) as archive:
        assert "ppt/slides/slide2.xml" in archive.namelist()
    with zipfile.ZipFile(io.BytesIO(xlsx.data)) as archive:
        assert "xl/worksheets/sheet1.xml" in archive.namelist()
    workbook = load_workbook(io.BytesIO(xlsx.data), data_only=False)
    assert workbook["Data"]["B2"].value == 42
    assert workbook["Data"].freeze_panes == "A2"
    reader = PdfReader(io.BytesIO(pdf.data))
    assert "Quarterly report" in reader.pages[0].extract_text()
    assert "A short report." in reader.pages[0].extract_text()


def test_spreadsheet_keeps_untrusted_formula_like_text_as_text() -> None:
    asset = render_xlsx(
        "Safe workbook",
        {
            "sheets": [
                {
                    "name": "Input",
                    "headers": ["=1+1"],
                    "rows": [["=HYPERLINK('https://bad')"]],
                }
            ]
        },
    )
    sheet = load_workbook(io.BytesIO(asset.data), data_only=False)["Input"]
    assert sheet["A1"].data_type == "s"
    assert sheet["A2"].data_type == "s"
    assert sheet["A2"].value.startswith("=HYPERLINK")


def test_local_chart_diagram_and_poster_are_valid_renderable_assets() -> None:
    chart = render_chart("Quarterly totals", {"labels": ["East", "West"], "values": [3, 5]})
    diagram = render_diagram(
        "Review flow",
        {"nodes": ["Draft", "Review"], "edges": [{"from": "Draft", "to": "Review"}]},
    )
    poster = render_poster("Launch", {"subtitle": "Ready", "width": 512, "height": 512})
    assert b"<svg" in chart.data and b"Quarterly totals" in chart.data
    assert b"marker-end" in diagram.data and b"Draft" in diagram.data
    from PIL import Image

    with Image.open(io.BytesIO(poster.data)) as image:
        assert image.format == "PNG"
        assert image.size == (512, 512)


def test_renderer_rejects_malformed_structured_content() -> None:
    with pytest.raises(CreativeError, match="slides"):
        render_pptx("Bad", {"slides": []})
    with pytest.raises(CreativeError, match="row"):
        render_xlsx("Bad", {"sheets": [{"name": "Data", "headers": ["a"], "rows": [[1, 2]]}]})
    with pytest.raises(CreativeError, match="reference existing"):
        render_diagram("Bad", {"nodes": ["A"], "edges": [{"from": "A", "to": "missing"}]})
    assert render_markdown("Okay", {"sections": [{"text": "body"}]}).data.startswith(b"# Okay")


def _wait_for_job(client: TestClient, job_id: str) -> dict[str, object]:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        job = client.get(f"/api/v1/creative/jobs/{job_id}").json()
        if job["status"] in {"succeeded", "failed", "canceled"}:
            return job
        time.sleep(0.02)
    raise AssertionError("creative job did not finish within five seconds")


def test_api_creates_downloads_and_deletes_local_artifacts(client: TestClient) -> None:
    response = client.post(
        "/api/v1/creative/jobs",
        json={
            "kind": "docx",
            "title": "API report",
            "payload": {"sections": [{"heading": "Overview", "text": "Download me."}]},
        },
    )
    assert response.status_code == 202
    completed = _wait_for_job(client, response.json()["id"])
    assert completed["status"] == "succeeded"
    artifact_id = completed["artifact_id"]

    gallery = client.get("/api/v1/artifacts")
    assert gallery.status_code == 200
    artifact = gallery.json()["items"][0]
    assert artifact["id"] == artifact_id
    download = client.get(artifact["download_url"])
    assert download.status_code == 200
    assert download.headers["content-disposition"].startswith("attachment;")
    with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
        assert "word/document.xml" in archive.namelist()
    service = client.app.state.creative_studio_service
    artifact_path = service.root / f"{artifact_id}.docx"
    artifact_path.write_bytes(b"tampered")
    corrupted = client.get(artifact["download_url"])
    assert corrupted.status_code == 500
    assert corrupted.json()["detail"]["code"] == "artifact_integrity_failed"
    artifact_path.write_bytes(download.content)

    removed = client.delete(f"/api/v1/artifacts/{artifact_id}")
    assert removed.status_code == 204
    assert client.get(artifact["download_url"]).status_code == 404
    assert client.get(f"/api/v1/creative/jobs/{completed['id']}").json()["artifact_id"] is None


def test_paid_image_generation_requires_backend_gate_and_per_task_authorization(
    tmp_path,
) -> None:
    settings = Settings(environment="test", data_dir=tmp_path, image_generation_enabled=False)
    database = Database.for_path(tmp_path / "jarvis.sqlite3")
    database.migrate()
    service = CreativeStudioService(database, settings)
    try:
        with pytest.raises(CreativeError) as disabled:
            asyncio.run(
                service.create_job("image", "No", {"prompt": "a tree"}, paid_authorized=True)
            )
        assert disabled.value.code == "media_provider_not_configured"
        missing_adapter = CreativeStudioService(
            database,
            Settings(
                environment="test",
                data_dir=tmp_path,
                image_generation_enabled=True,
                openai_api_key="test-key",
            ),
        )
        assert not missing_adapter.image_provider_configured()
        with pytest.raises(CreativeError) as not_ready:
            asyncio.run(
                missing_adapter.create_job(
                    "image", "No adapter", {"prompt": "a tree"}, paid_authorized=True
                )
            )
        assert not_ready.value.code == "media_provider_not_configured"
        assert service.list_jobs() == []
    finally:
        asyncio.run(service.shutdown())
        database.dispose()


def test_image_provider_failure_creates_no_downloadable_artifact(tmp_path) -> None:
    class FailingImageProvider:
        calls = 0

        async def generate(self, prompt: str, model: str) -> RenderedAsset:
            self.calls += 1
            raise CreativeError("image_provider_failed", "Provider failed safely.", 502)

        async def edit(
            self, prompt: str, model: str, image: bytes, media_type: str
        ) -> RenderedAsset:
            raise AssertionError("edit not expected")

        async def close(self) -> None:
            return None

    async def run() -> None:
        database = Database.for_path(tmp_path / "jarvis.sqlite3")
        database.migrate()
        provider = FailingImageProvider()
        settings = Settings(
            environment="test",
            data_dir=tmp_path,
            image_generation_enabled=True,
            openai_api_key="test-key",
        )
        service = CreativeStudioService(database, settings, provider)
        try:
            with pytest.raises(CreativeError) as unauthorized:
                await service.create_job("image", "No consent", {"prompt": "a tree"})
            assert unauthorized.value.code == "paid_media_confirmation_required"
            job = await service.create_job(
                "image", "Authorized", {"prompt": "a tree"}, paid_authorized=True
            )
            await service._tasks[job.id]
            failed = service.get_job(job.id)
            assert failed.status == "failed"
            assert failed.error_code == "image_provider_failed"
            assert provider.calls == 1
            assert service.list_artifacts() == []
        finally:
            await service.shutdown()
            database.dispose()

    asyncio.run(run())


def test_canceling_an_in_flight_paid_job_does_not_create_an_artifact(tmp_path) -> None:
    class WaitingImageProvider:
        def __init__(self) -> None:
            self.started = asyncio.Event()

        async def generate(self, prompt: str, model: str) -> RenderedAsset:
            self.started.set()
            await asyncio.Event().wait()
            raise AssertionError("unreachable")

        async def edit(
            self, prompt: str, model: str, image: bytes, media_type: str
        ) -> RenderedAsset:
            raise AssertionError("edit not expected")

        async def close(self) -> None:
            return None

    async def run() -> None:
        database = Database.for_path(tmp_path / "cancel.sqlite3")
        database.migrate()
        provider = WaitingImageProvider()
        settings = Settings(
            environment="test",
            data_dir=tmp_path,
            image_generation_enabled=True,
            openai_api_key="test-key",
        )
        service = CreativeStudioService(database, settings, provider)
        try:
            job = await service.create_job(
                "image", "Cancel me", {"prompt": "a tree"}, paid_authorized=True
            )
            await asyncio.wait_for(provider.started.wait(), timeout=2)
            canceled = await service.cancel_job(job.id)
            assert canceled.status == "canceled"
            assert service.list_artifacts() == []
        finally:
            await service.shutdown()
            database.dispose()

    asyncio.run(run())
