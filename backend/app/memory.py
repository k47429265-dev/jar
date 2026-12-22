"""Local explicit memory and bounded keyword-indexed document knowledge base."""

from __future__ import annotations

import hashlib
import io
import re
import zipfile
from datetime import UTC, datetime
from pathlib import PurePosixPath
from uuid import uuid4
from xml.etree import ElementTree

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import ConversationSummary, KnowledgeChunk, KnowledgeDocument, MemoryEntry
from app.schemas import contains_credential_like_value

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_DOCUMENT_CHARS = 5_000_000
CHUNK_CHARS = 1200
CHUNK_OVERLAP = 120
_ALLOWED_EXTENSIONS = {".txt", ".md", ".csv", ".pdf", ".docx", ".xlsx"}
_WORDS = re.compile(r"[\w]{2,}", re.UNICODE)
_EXPLICIT_REMEMBER = re.compile(
    r"^\s*(?:please\s+)?remember(?:\s+that)?\s+(.{3,4000})\s*$", re.IGNORECASE | re.DOTALL
)


def explicit_memory_request(text: str) -> tuple[str, str] | None:
    """Recognize only an explicit leading remember command; ordinary chat is never learned."""
    match = _EXPLICIT_REMEMBER.fullmatch(text)
    if not match:
        return None
    content = match.group(1).strip().rstrip(".")
    if not content:
        return None
    category = (
        "preference"
        if re.search(r"\b(prefer|preference|like|dislike|avoid)\b", content, re.IGNORECASE)
        else "fact"
    )
    return category, content


class KnowledgeInputError(ValueError):
    """A safe, user-correctable memory or document input error."""


def _scope(scope_type: str, scope_id: str | None) -> tuple[str, str | None]:
    if scope_type not in {"user", "project"}:
        raise KnowledgeInputError("Scope must be user or project.")
    if scope_type == "user" and scope_id is not None:
        raise KnowledgeInputError("User scope cannot have a project identifier.")
    if scope_type == "project" and (
        not scope_id or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", scope_id)
    ):
        raise KnowledgeInputError("A valid project identifier is required.")
    return scope_type, scope_id


def _read_zip_member(archive: zipfile.ZipFile, name: str) -> bytes:
    entries = archive.infolist()
    if len(entries) > 2000 or sum(item.file_size for item in entries) > MAX_DOCUMENT_CHARS:
        raise KnowledgeInputError("The office document expands beyond the safe indexing limit.")
    member = archive.getinfo(name)
    if member.file_size > MAX_DOCUMENT_CHARS:
        raise KnowledgeInputError("The office document expands beyond the safe indexing limit.")
    return archive.read(name)


def _read_docx(data: bytes) -> list[tuple[str, str]]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        root = ElementTree.fromstring(_read_zip_member(archive, "word/document.xml"))
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    result = []
    for index, paragraph in enumerate(root.findall(".//w:p", ns), 1):
        text = "".join(item.text or "" for item in paragraph.findall(".//w:t", ns)).strip()
        if text:
            result.append((f"paragraph {index}", text))
    return result


def _read_xlsx(data: bytes) -> list[tuple[str, str]]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        ns = {
            "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
            "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
        }
        workbook = ElementTree.fromstring(_read_zip_member(archive, "xl/workbook.xml"))
        rels_root = ElementTree.fromstring(_read_zip_member(archive, "xl/_rels/workbook.xml.rels"))
        rels = {item.attrib["Id"]: item.attrib["Target"] for item in rels_root}
        strings: list[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            shared = ElementTree.fromstring(_read_zip_member(archive, "xl/sharedStrings.xml"))
            strings = [
                "".join(t.text or "" for t in item.findall(".//m:t", ns))
                for item in shared.findall("m:si", ns)
            ]
        output: list[tuple[str, str]] = []
        for sheet in workbook.findall(".//m:sheet", ns):
            name = sheet.attrib.get("name", "Sheet")
            target = rels.get(sheet.attrib.get(f"{{{ns['r']}}}id", ""))
            if not target:
                continue
            path = PurePosixPath("xl") / target
            if str(path).startswith("xl/../"):
                continue
            root = ElementTree.fromstring(_read_zip_member(archive, str(path)))
            for row in root.findall(".//m:sheetData/m:row", ns):
                cells = []
                for cell in row.findall("m:c", ns):
                    value = cell.find("m:v", ns)
                    if value is None:
                        inline = cell.find("m:is", ns)
                        text = (
                            ""
                            if inline is None
                            else "".join(t.text or "" for t in inline.findall(".//m:t", ns))
                        )
                    else:
                        text = value.text or ""
                        if (
                            cell.attrib.get("t") == "s"
                            and text.isdigit()
                            and int(text) < len(strings)
                        ):
                            text = strings[int(text)]
                    if text:
                        cells.append(f"{cell.attrib.get('r', '')}={text}")
                if cells:
                    output.append(
                        (f"sheet {name}, row {row.attrib.get('r', '?')}", " | ".join(cells))
                    )
        return output


def extract_document(filename: str, data: bytes) -> list[tuple[str, str]]:
    """Extract bounded plain text with page, paragraph, line, or spreadsheet-row locations."""
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix not in _ALLOWED_EXTENSIONS:
        raise KnowledgeInputError("Supported files are TXT, Markdown, CSV, PDF, DOCX, and XLSX.")
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise KnowledgeInputError("The document must be non-empty and no larger than 10 MiB.")
    try:
        if suffix in {".txt", ".md", ".csv"}:
            text = data.decode("utf-8-sig")
            lines = text.splitlines()
            records = []
            current: list[str] = []
            start_line = 1
            for index, line in enumerate(lines, 1):
                current.append(line)
                if sum(len(part) + 1 for part in current) >= CHUNK_CHARS or index == len(lines):
                    records.append((f"line {start_line}-{index}", "\n".join(current)))
                    current = []
                    start_line = index + 1
            return records
        if suffix == ".docx":
            return _read_docx(data)
        if suffix == ".xlsx":
            return _read_xlsx(data)
        if suffix == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data), strict=False)
            pages = [
                (f"page {index}", page.extract_text() or "")
                for index, page in enumerate(reader.pages, 1)
            ]
            return pages
    except KnowledgeInputError:
        raise
    except Exception:
        raise KnowledgeInputError("The document format could not be safely read.") from None
    raise KnowledgeInputError("The document format is not supported.")


def _chunk_records(records: list[tuple[str, str]]) -> list[tuple[str, str]]:
    combined: list[tuple[str, str]] = []
    for location, text in records:
        normalized = " ".join(text.split())
        for offset in range(0, len(normalized), CHUNK_CHARS - CHUNK_OVERLAP):
            part = normalized[offset : offset + CHUNK_CHARS]
            if part.strip():
                suffix = (
                    f" · segment {offset // (CHUNK_CHARS - CHUNK_OVERLAP) + 1}"
                    if len(normalized) > CHUNK_CHARS
                    else ""
                )
                combined.append((location + suffix, part))
    return combined


def _terms(text: str) -> set[str]:
    return {word.casefold() for word in _WORDS.findall(text)}


class MemoryKnowledgeService:
    """Transactional operations for explicit memories and searchable source chunks."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create_memory(
        self, category: str, content: str, scope_type: str = "user", scope_id: str | None = None
    ) -> MemoryEntry:
        if category not in {"preference", "profile", "project", "fact"}:
            raise KnowledgeInputError("Choose preference, profile, project, or fact.")
        content = content.strip()
        if not content or len(content) > 4000:
            raise KnowledgeInputError("Memory text must be between 1 and 4000 characters.")
        if contains_credential_like_value(content):
            raise KnowledgeInputError("Credential-like values cannot be saved as memory.")
        scope_type, scope_id = _scope(scope_type, scope_id)
        now = datetime.now(UTC)
        entry = MemoryEntry(
            id=str(uuid4()),
            category=category,
            content=content,
            scope_type=scope_type,
            scope_id=scope_id,
            created_at=now,
            updated_at=now,
        )
        self.session.add(entry)
        self.session.commit()
        return entry

    def list_memories(
        self, query: str = "", scope_type: str = "user", scope_id: str | None = None
    ) -> list[MemoryEntry]:
        scope_type, scope_id = _scope(scope_type, scope_id)
        statement = select(MemoryEntry).where(MemoryEntry.scope_type == scope_type)
        if scope_type == "project":
            statement = statement.where(MemoryEntry.scope_id == scope_id)
        rows = list(
            self.session.scalars(statement.order_by(MemoryEntry.updated_at.desc()).limit(500))
        )
        terms = _terms(query)
        if terms:
            rows = [row for row in rows if terms & _terms(row.content)]
        return rows

    def update_memory(self, identifier: str, content: str, category: str) -> MemoryEntry | None:
        entry = self.session.get(MemoryEntry, identifier)
        if entry is None:
            return None
        content = content.strip()
        if not content or len(content) > 4000:
            raise KnowledgeInputError("Memory text must be between 1 and 4000 characters.")
        if contains_credential_like_value(content):
            raise KnowledgeInputError("Credential-like values cannot be saved as memory.")
        if category not in {"preference", "profile", "project", "fact"}:
            raise KnowledgeInputError("Choose preference, profile, project, or fact.")
        entry.content = content
        entry.category = category
        entry.updated_at = datetime.now(UTC)
        self.session.commit()
        return entry

    def delete_memory(self, identifier: str) -> None:
        self.session.execute(delete(MemoryEntry).where(MemoryEntry.id == identifier))
        self.session.commit()

    def add_document(
        self, filename: str, data: bytes, scope_type: str = "user", scope_id: str | None = None
    ) -> KnowledgeDocument:
        scope_type, scope_id = _scope(scope_type, scope_id)
        safe_name = PurePosixPath(filename.replace("\\", "/")).name[:255]
        if not safe_name:
            raise KnowledgeInputError("A valid file name is required.")
        records = extract_document(safe_name, data)
        if sum(len(text) for _, text in records) > MAX_DOCUMENT_CHARS:
            raise KnowledgeInputError("Extracted text exceeds the 5 MB indexing limit.")
        pieces = _chunk_records(records)
        if not pieces:
            raise KnowledgeInputError("No searchable text was found in the document.")
        now = datetime.now(UTC)
        document = KnowledgeDocument(
            id=str(uuid4()),
            filename=safe_name,
            media_type={
                ".txt": "text/plain",
                ".md": "text/markdown",
                ".csv": "text/csv",
                ".pdf": "application/pdf",
                ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            }[PurePosixPath(safe_name).suffix.lower()],
            sha256=hashlib.sha256(data).hexdigest(),
            scope_type=scope_type,
            scope_id=scope_id,
            created_at=now,
        )
        document.chunks = [
            KnowledgeChunk(id=str(uuid4()), ordinal=index, source_location=location, content=text)
            for index, (location, text) in enumerate(pieces)
        ]
        self.session.add(document)
        self.session.commit()
        return document

    def list_documents(
        self, scope_type: str = "user", scope_id: str | None = None
    ) -> list[KnowledgeDocument]:
        scope_type, scope_id = _scope(scope_type, scope_id)
        statement = select(KnowledgeDocument).where(KnowledgeDocument.scope_type == scope_type)
        if scope_type == "project":
            statement = statement.where(KnowledgeDocument.scope_id == scope_id)
        return list(
            self.session.scalars(statement.order_by(KnowledgeDocument.created_at.desc()).limit(500))
        )

    def delete_document(self, identifier: str) -> None:
        document = self.session.get(KnowledgeDocument, identifier)
        if document is not None:
            self.session.delete(document)
            self.session.commit()

    def search_documents(
        self, query: str, scope_type: str = "user", scope_id: str | None = None, limit: int = 5
    ) -> list[dict[str, str | int]]:
        scope_type, scope_id = _scope(scope_type, scope_id)
        terms = _terms(query)
        if not terms:
            return []
        statement = (
            select(KnowledgeChunk, KnowledgeDocument)
            .join(KnowledgeDocument)
            .where(
                KnowledgeDocument.scope_type == scope_type, KnowledgeDocument.scope_id == scope_id
            )
        )
        rows = self.session.execute(statement).all()
        ranked = []
        for chunk, document in rows:
            chunk_terms = _terms(chunk.content)
            overlap = terms & chunk_terms
            if overlap:
                score = len(overlap) / (len(terms) ** 0.5 * len(chunk_terms) ** 0.5)
                ranked.append((score, chunk, document))
        ranked.sort(key=lambda item: (-item[0], item[2].filename, item[1].ordinal))
        return [
            {
                "document_id": doc.id,
                "filename": doc.filename,
                "source_location": chunk.source_location,
                "excerpt": chunk.content[:700],
                "score": round(score, 4),
            }
            for score, chunk, doc in ranked[: max(1, min(limit, 10))]
        ]

    def retrieve_context(self, query: str, project_id: str | None) -> list[str]:
        memories = self.list_memories(query, "user")
        if project_id:
            memories += self.list_memories(query, "project", project_id)
        context = [f"Remembered ({item.category}): {item.content}" for item in memories[:6]]
        for item in self.search_documents(query, "user", None, 3):
            context.append(
                f"Source {item['filename']} — {item['source_location']}: {item['excerpt']}"
            )
        if project_id:
            for item in self.search_documents(query, "project", project_id, 3):
                context.append(
                    f"Project source {item['filename']} — {item['source_location']}: "
                    f"{item['excerpt']}"
                )
        return context

    def refresh_summary(self, conversation_id: str, messages: list[tuple[str, str]]) -> str:
        """Extract a bounded recent-turn digest without model calls or hidden persistence."""
        selected = messages[:-12]
        if not selected:
            return ""
        lines = [f"{role}: {content[:300]}" for role, content in selected[-24:]]
        summary = "Earlier conversation context (extractive):\n" + "\n".join(lines)
        summary = summary[:6000]
        row = self.session.get(ConversationSummary, conversation_id)
        now = datetime.now(UTC)
        if row is None:
            self.session.add(
                ConversationSummary(
                    conversation_id=conversation_id, content=summary, updated_at=now
                )
            )
        else:
            row.content, row.updated_at = summary, now
        self.session.commit()
        return summary
