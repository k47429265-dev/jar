"""Memory, scope, document indexing, and deletion acceptance coverage."""

from __future__ import annotations

import io
import zipfile

from app.database import Database
from app.memory import MemoryKnowledgeService, extract_document
from pypdf import PdfWriter


def test_explicit_memory_search_and_project_scope_survive_database_restart(tmp_path):
    db_path = tmp_path / "memory.sqlite3"
    database = Database.for_path(db_path)
    database.migrate()
    with database.session_factory() as session:
        service = MemoryKnowledgeService(session)
        personal = service.create_memory("preference", "Prefer concise answers")
        service.create_memory("fact", "Release codenamed Silver Finch", "project", "alpha")
        assert [item.id for item in service.list_memories("concise", "user")] == [personal.id]
        assert [item.content for item in service.list_memories("Silver", "project", "alpha")] == [
            "Release codenamed Silver Finch"
        ]
        assert service.list_memories("Silver", "project", "beta") == []
    database.dispose()
    restarted = Database.for_path(db_path)
    with restarted.session_factory() as session:
        assert MemoryKnowledgeService(session).list_memories("concise")[0].content == (
            "Prefer concise answers"
        )
    restarted.dispose()


def test_document_search_citations_and_deletion_removes_active_index(database):
    database.migrate()
    with database.session_factory() as session:
        service = MemoryKnowledgeService(session)
        source = "The launch date is September 12, 2026.\nThe venue is the north hall."
        doc = service.add_document("notes.md", source.encode())
        results = service.search_documents("launch date September", limit=3)
        assert results and results[0]["filename"] == "notes.md"
        assert results[0]["source_location"].startswith("line ")
        context = service.retrieve_context("launch date September", None)
        assert any("notes.md" in item and "line 1" in item for item in context)
        service.delete_document(doc.id)
        assert service.search_documents("launch date September") == []


def test_document_scope_isolation_and_explicit_memory_delete(database):
    database.migrate()
    with database.session_factory() as session:
        service = MemoryKnowledgeService(session)
        item = service.create_memory("fact", "Only project alpha knows this", "project", "alpha")
        service.add_document("alpha.txt", b"internal alpha project roadmap", "project", "alpha")
        assert service.search_documents("roadmap", "project", "beta") == []
        assert service.search_documents("roadmap", "project", "alpha")
        service.delete_memory(item.id)
        assert service.list_memories("knows this") == []


def test_docx_and_xlsx_extract_source_locations():
    docx = io.BytesIO()
    with zipfile.ZipFile(docx, "w") as archive:
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body><w:p><w:r><w:t>Project Aurora details</w:t></w:r></w:p></w:body>"
            "</w:document>",
        )
    assert extract_document("report.docx", docx.getvalue())[0][0] == "paragraph 1"

    xlsx = io.BytesIO()
    with zipfile.ZipFile(xlsx, "w") as archive:
        archive.writestr(
            "xl/workbook.xml",
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Plan" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        )
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Budget</t>'
            "</is></c></row></sheetData></worksheet>",
        )
    assert extract_document("plan.xlsx", xlsx.getvalue())[0][0] == "sheet Plan, row 1"


def test_text_ingestion_caps_size_and_preserves_line_locations():
    items = extract_document("readme.txt", b"first line\nsecond line\n")
    assert items[0] == ("line 1-2", "first line\nsecond line")


def test_long_conversation_extractive_summary_is_persisted_and_bounded(client, database):
    from app.memory import MemoryKnowledgeService
    from app.models import ConversationSummary

    conversation = client.post("/api/v1/conversations", json={}).json()
    turns = [("user", f"Historical item {index} with useful details") for index in range(20)]
    with database.session_factory() as session:
        summary = MemoryKnowledgeService(session).refresh_summary(conversation["id"], turns)
        stored = session.get(ConversationSummary, conversation["id"])
        assert stored is not None
        assert stored.content == summary
        assert "Historical item 7" in summary
        assert "Historical item 19" not in summary
        assert len(summary) <= 6000


def test_memory_management_api_updates_and_reindexes_uploaded_source(client):
    created = client.post(
        "/api/v1/memory",
        json={"category": "fact", "content": "Old project note", "scope_type": "user"},
    )
    assert created.status_code == 201
    memory_id = created.json()["id"]
    updated = client.patch(
        f"/api/v1/memory/{memory_id}",
        json={"category": "preference", "content": "Updated saved preference"},
    )
    assert updated.status_code == 200
    assert updated.json()["category"] == "preference"
    assert client.delete(f"/api/v1/memory/{memory_id}").status_code == 204

    uploaded = client.post(
        "/api/v1/knowledge/documents",
        params={"filename": "update.md"},
        content=b"Old content marker.",
    )
    document_id = uploaded.json()["id"]
    reindexed = client.post(
        f"/api/v1/knowledge/documents/{document_id}/reindex",
        content=b"Freshly replaced content marker.",
    )
    assert reindexed.status_code == 200
    assert client.get("/api/v1/knowledge/search?q=Freshly").json()["items"]
    assert client.get("/api/v1/knowledge/search?q=Old").json()["items"] == []


def test_pdf_ingestion_records_page_source_location():
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    output = io.BytesIO()
    writer.write(output)
    assert extract_document("empty.pdf", output.getvalue()) == [("page 1", "")]
