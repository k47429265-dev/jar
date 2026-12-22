"""Local creative asset renderers, optional image provider, and artifact/job registry."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import html
import io
import json
import math
import os
import re
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol
from uuid import uuid4

from sqlalchemy import func, select, update

from app.config import Settings
from app.database import Database
from app.models import CreativeArtifact, CreativeMediaJob

MAX_CONCURRENT_JOBS = 2
MAX_TITLE = 160
MAX_PROMPT = 8_000
MAX_CONTENT_CHARS = 250_000
MAX_SLIDES = 40
MAX_TABLE_ROWS = 10_000
MAX_COLUMNS = 100

ArtifactKind = Literal[
    "markdown",
    "docx",
    "pptx",
    "xlsx",
    "pdf",
    "chart",
    "diagram",
    "poster",
    "image",
    "image_edit",
]


class CreativeError(Exception):
    """Expected, safe-to-report creative operation failure."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class RenderedAsset:
    data: bytes
    extension: str
    media_type: str
    provider_metadata: dict[str, Any]


class ImageGenerationProvider(Protocol):
    """Provider-neutral image generation/edit contract."""

    async def generate(self, prompt: str, model: str) -> RenderedAsset: ...

    async def edit(
        self, prompt: str, model: str, image: bytes, media_type: str
    ) -> RenderedAsset: ...

    async def close(self) -> None: ...


def _clean_text(value: object, name: str, maximum: int = 12_000) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise CreativeError(
            "invalid_content", f"{name} must be non-empty and no longer than {maximum} characters."
        )
    return value.strip()


def _list(value: object, name: str, maximum: int) -> list[Any]:
    if not isinstance(value, list) or not value or len(value) > maximum:
        raise CreativeError(
            "invalid_content", f"{name} must contain between 1 and {maximum} items."
        )
    return value


def _paragraphs(payload: dict[str, Any]) -> list[dict[str, Any]]:
    values = _list(payload.get("sections"), "sections", 200)
    result: list[dict[str, Any]] = []
    total = 0
    for value in values:
        if not isinstance(value, dict):
            raise CreativeError("invalid_content", "Each document section must be an object.")
        heading = value.get("heading", "")
        text = value.get("text", "")
        level = value.get("level", 1)
        if (
            not isinstance(heading, str)
            or len(heading) > 240
            or not isinstance(text, str)
            or len(text) > 20_000
        ):
            raise CreativeError(
                "invalid_content", "Document headings or section text exceed their limits."
            )
        if not isinstance(level, int) or not 1 <= level <= 3:
            raise CreativeError("invalid_content", "Section heading level must be 1, 2, or 3.")
        total += len(heading) + len(text)
        result.append({"heading": heading.strip(), "text": text.strip(), "level": level})
    if total > MAX_CONTENT_CHARS:
        raise CreativeError(
            "invalid_content", "Document content exceeds the 250,000 character limit."
        )
    return result


def render_markdown(title: str, payload: dict[str, Any]) -> RenderedAsset:
    sections = _paragraphs(payload)
    lines = [f"# {title}", ""]
    for section in sections:
        if section["heading"]:
            lines.extend(["#" * section["level"] + " " + section["heading"], ""])
        if section["text"]:
            lines.extend([section["text"], ""])
    data = "\n".join(lines).encode("utf-8")
    return RenderedAsset(data, "md", "text/markdown; charset=utf-8", {"provider": "local-template"})


def render_docx(title: str, payload: dict[str, Any]) -> RenderedAsset:
    from docx import Document

    document = Document()
    document.core_properties.title = title
    document.add_heading(title, 0)
    for section in _paragraphs(payload):
        if section["heading"]:
            document.add_heading(section["heading"], level=section["level"])
        if section["text"]:
            for paragraph in section["text"].split("\n\n"):
                document.add_paragraph(paragraph)
    tables = payload.get("tables", [])
    if not isinstance(tables, list) or len(tables) > 20:
        raise CreativeError("invalid_content", "At most 20 document tables are supported.")
    for table_data in tables:
        if not isinstance(table_data, dict):
            raise CreativeError("invalid_content", "Each table must be an object.")
        rows = _list(table_data.get("rows"), "table rows", 500)
        headers = table_data.get("headers", [])
        if not isinstance(headers, list) or len(headers) > MAX_COLUMNS:
            raise CreativeError("invalid_content", "Table headers exceed the column limit.")
        matrix = ([headers] if headers else []) + rows
        if not matrix or any(not isinstance(row, list) or len(row) > MAX_COLUMNS for row in matrix):
            raise CreativeError(
                "invalid_content", "Document table rows must be arrays of at most 100 cells."
            )
        table = document.add_table(rows=len(matrix), cols=max(len(row) for row in matrix))
        table.style = "Light Shading Accent 1"
        for row_index, row in enumerate(matrix):
            for column_index, cell_value in enumerate(row):
                table.cell(row_index, column_index).text = str(cell_value)[:2_000]
    output = io.BytesIO()
    document.save(output)
    return RenderedAsset(
        output.getvalue(),
        "docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        {"provider": "python-docx", "template": "basic-report-v1"},
    )


def render_pptx(title: str, payload: dict[str, Any]) -> RenderedAsset:
    from pptx import Presentation
    from pptx.util import Pt

    slides_data = _list(payload.get("slides"), "slides", MAX_SLIDES)
    presentation = Presentation()
    presentation.core_properties.title = title
    for index, value in enumerate(slides_data):
        if not isinstance(value, dict):
            raise CreativeError("invalid_content", "Each slide must be an object.")
        slide = presentation.slides.add_slide(presentation.slide_layouts[0 if index == 0 else 1])
        slide.shapes.title.text = _clean_text(value.get("title", title), "Slide title", 240)
        bullets = value.get("bullets", [])
        if (
            not isinstance(bullets, list)
            or len(bullets) > 20
            or any(not isinstance(item, str) or len(item) > 2_000 for item in bullets)
        ):
            raise CreativeError(
                "invalid_content", "Each slide may contain up to 20 short bullet points."
            )
        if index == 0:
            subtitle = value.get("subtitle", "")
            if subtitle:
                slide.placeholders[1].text = _clean_text(subtitle, "Slide subtitle", 500)
        else:
            frame = slide.placeholders[1].text_frame
            frame.clear()
            for bullet_index, bullet in enumerate(bullets):
                paragraph = frame.paragraphs[0] if bullet_index == 0 else frame.add_paragraph()
                paragraph.text = bullet
                paragraph.level = 0
                paragraph.font.size = Pt(22)
    output = io.BytesIO()
    presentation.save(output)
    return RenderedAsset(
        output.getvalue(),
        "pptx",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        {"provider": "python-pptx", "template": "structured-slides-v1"},
    )


def _safe_cell(value: Any) -> str | int | float | bool | None:
    if value is None or isinstance(value, bool | int | float):
        if isinstance(value, float) and not math.isfinite(value):
            raise CreativeError("invalid_content", "Spreadsheet numbers must be finite.")
        return value
    if isinstance(value, str) and len(value) <= 32_000:
        return value
    raise CreativeError(
        "invalid_content", "Spreadsheet cells must be short text, numbers, booleans, or empty."
    )


def render_xlsx(title: str, payload: dict[str, Any]) -> RenderedAsset:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    sheets = _list(payload.get("sheets"), "sheets", 20)
    workbook = Workbook()
    workbook.remove(workbook.active)
    workbook.properties.title = title
    for sheet_data in sheets:
        if not isinstance(sheet_data, dict):
            raise CreativeError("invalid_content", "Each spreadsheet sheet must be an object.")
        raw_name = _clean_text(sheet_data.get("name", "Sheet"), "Sheet name", 31)
        name = re.sub(r"[\\/*?:\[\]]", "_", raw_name)[:31] or "Sheet"
        if name in workbook.sheetnames:
            raise CreativeError("invalid_content", "Spreadsheet sheet names must be unique.")
        headers = sheet_data.get("headers", [])
        rows = sheet_data.get("rows", [])
        if not isinstance(headers, list) or not headers or len(headers) > MAX_COLUMNS:
            raise CreativeError(
                "invalid_content", "Each sheet needs between 1 and 100 column headers."
            )
        if not isinstance(rows, list) or len(rows) > MAX_TABLE_ROWS:
            raise CreativeError("invalid_content", "A sheet may contain at most 10,000 data rows.")
        if any(not isinstance(row, list) or len(row) != len(headers) for row in rows):
            raise CreativeError(
                "invalid_content", "Every spreadsheet row must match the header column count."
            )
        worksheet = workbook.create_sheet(name)
        worksheet.append([_safe_cell(cell) for cell in headers])
        for cell in worksheet[1]:
            if isinstance(cell.value, str):
                cell.data_type = "s"
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="334155")
            cell.alignment = Alignment(wrap_text=True)
        for row in rows:
            worksheet.append([_safe_cell(cell) for cell in row])
            for cell in worksheet[worksheet.max_row]:
                if isinstance(cell.value, str):
                    # Prevent spreadsheet formula interpretation for generated user text.
                    cell.data_type = "s"
        worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = worksheet.dimensions
        for column_index, header in enumerate(headers, 1):
            longest = max(
                [len(str(header))] + [len(str(row[column_index - 1] or "")) for row in rows[:500]]
            )
            worksheet.column_dimensions[get_column_letter(column_index)].width = min(
                50, max(10, longest + 2)
            )
    output = io.BytesIO()
    workbook.save(output)
    return RenderedAsset(
        output.getvalue(),
        "xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        {"provider": "openpyxl", "template": "formatted-data-v1"},
    )


def render_pdf(title: str, payload: dict[str, Any]) -> RenderedAsset:
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    output = io.BytesIO()
    document = SimpleDocTemplate(
        output, pagesize=letter, title=title, rightMargin=0.7 * inch, leftMargin=0.7 * inch
    )
    styles = getSampleStyleSheet()
    story: list[Any] = [Paragraph(escape(title), styles["Title"]), Spacer(1, 12)]
    for section in _paragraphs(payload):
        if section["heading"]:
            story.append(
                Paragraph(escape(section["heading"]), styles[f"Heading{section['level']}"])
            )
        if section["text"]:
            safe_text = escape(section["text"]).replace("\n", "<br/>")
            story.append(Paragraph(safe_text, styles["BodyText"]))
            story.append(Spacer(1, 6))
    tables = payload.get("tables", [])
    if not isinstance(tables, list) or len(tables) > 20:
        raise CreativeError("invalid_content", "At most 20 PDF tables are supported.")
    for item in tables:
        if not isinstance(item, dict):
            raise CreativeError("invalid_content", "Each table must be an object.")
        headers = item.get("headers", [])
        rows = _list(item.get("rows"), "table rows", 500)
        matrix = ([headers] if headers else []) + rows
        if not matrix or any(not isinstance(row, list) or len(row) > MAX_COLUMNS for row in matrix):
            raise CreativeError(
                "invalid_content", "PDF table rows must be arrays of at most 100 cells."
            )
        table = Table(
            [
                [Paragraph(escape(str(cell)[:2000]), styles["BodyText"]) for cell in row]
                for row in matrix
            ],
            repeatRows=1 if headers else 0,
        )
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.extend([table, Spacer(1, 10)])
    document.build(story)
    return RenderedAsset(
        output.getvalue(),
        "pdf",
        "application/pdf",
        {"provider": "reportlab", "template": "basic-report-v1"},
    )


def render_chart(title: str, payload: dict[str, Any]) -> RenderedAsset:
    labels = _list(payload.get("labels"), "chart labels", 40)
    values = _list(payload.get("values"), "chart values", 40)
    if len(labels) != len(values) or any(
        not isinstance(label, str) or len(label) > 100 for label in labels
    ):
        raise CreativeError(
            "invalid_content",
            "Chart labels and values must have equal lengths and short text labels.",
        )
    if any(
        not isinstance(value, int | float) or isinstance(value, bool) or not math.isfinite(value)
        for value in values
    ):
        raise CreativeError("invalid_content", "Chart values must be finite numbers.")
    width, height = 900, 560
    margin_left, margin_bottom, margin_top = 80, 90, 80
    plot_height = height - margin_bottom - margin_top
    maximum = max(max(abs(float(value)) for value in values), 1.0)
    slot = (width - margin_left - 40) / len(values)
    bar_width = min(48, slot * 0.62)
    bars = []
    for index, (label, value) in enumerate(zip(labels, values, strict=True)):
        bar_height = abs(float(value)) / maximum * plot_height
        x = margin_left + index * slot + (slot - bar_width) / 2
        y = height - margin_bottom - bar_height
        bars.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_width:.1f}" '
            f'height="{bar_height:.1f}" rx="5" fill="#6675dd"/>'
            f'<text x="{x + bar_width / 2:.1f}" y="{y - 8:.1f}" '
            f'text-anchor="middle" class="value">{html.escape(str(value))}</text>'
            f'<text x="{x + bar_width / 2:.1f}" y="{height - margin_bottom + 25}" '
            f'text-anchor="middle" class="label">{html.escape(label[:28])}</text>'
        )
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}"
viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
<title id="title">{html.escape(title)}</title>
<desc id="desc">Bar chart with {len(labels)} categories.</desc>
<style>text{{font-family:Arial,sans-serif;fill:#1e293b}}.heading{{font-size:24px;font-weight:700}}
.label{{font-size:13px}}.value{{font-size:12px;font-weight:700}}</style>
<text x="{width / 2}" y="42" text-anchor="middle" class="heading">{html.escape(title)}</text>
<line x1="{margin_left}" y1="{height - margin_bottom}" x2="{width - 30}"
y2="{height - margin_bottom}" stroke="#64748b"/>{"".join(bars)}</svg>'''
    return RenderedAsset(
        svg.encode("utf-8"),
        "svg",
        "image/svg+xml",
        {"provider": "local-svg", "template": "bar-chart-v1"},
    )


def render_diagram(title: str, payload: dict[str, Any]) -> RenderedAsset:
    nodes = _list(payload.get("nodes"), "diagram nodes", 30)
    edges = payload.get("edges", [])
    if not isinstance(edges, list) or len(edges) > 60:
        raise CreativeError("invalid_content", "A diagram may contain at most 60 connections.")
    clean_nodes = [_clean_text(item, "Node label", 160) for item in nodes]
    if any(not isinstance(edge, dict) for edge in edges):
        raise CreativeError("invalid_content", "Diagram connections must be objects.")
    width, node_w, node_h, gap, top = 960, 260, 72, 56, 108
    columns = 3
    rows = math.ceil(len(clean_nodes) / columns)
    height = top + rows * (node_h + gap) + 35
    positions = {
        name: (40 + (index % columns) * 310, top + (index // columns) * (node_h + gap))
        for index, name in enumerate(clean_nodes)
    }
    connectors = []
    for edge in edges:
        source, target = edge.get("from"), edge.get("to")
        if source not in positions or target not in positions:
            raise CreativeError(
                "invalid_content", "Diagram connections must reference existing node labels."
            )
        x1, y1 = positions[source]
        x2, y2 = positions[target]
        connectors.append(
            f'<path d="M{x1 + node_w / 2},{y1 + node_h} '
            f"C{x1 + node_w / 2},{y1 + node_h + 24} "
            f'{x2 + node_w / 2},{y2 - 24} {x2 + node_w / 2},{y2}" '
            'fill="none" stroke="#64748b" stroke-width="3" marker-end="url(#arrow)"/>'
        )
    boxes = [
        f'<rect x="{x}" y="{y}" width="{node_w}" height="{node_h}" '
        'rx="14" fill="#eef2ff" stroke="#6675dd" stroke-width="2"/>'
        f'<text x="{x + node_w / 2}" y="{y + node_h / 2 + 5}" '
        f'text-anchor="middle" class="node">{html.escape(name)}</text>'
        for name, (x, y) in positions.items()
    ]
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}"
viewBox="0 0 {width} {height}" role="img" aria-labelledby="title">
<title id="title">{html.escape(title)}</title>
<defs><marker id="arrow" markerWidth="10" markerHeight="8" refX="8" refY="4" orient="auto">
<path d="M0,0 L10,4 L0,8 z" fill="#64748b"/></marker></defs>
<style>text{{font-family:Arial,sans-serif;fill:#1e293b}}.heading{{font-size:24px;font-weight:700}}
.node{{font-size:17px}}</style>
<text x="{width / 2}" y="48" text-anchor="middle" class="heading">{html.escape(title)}</text>
{"".join(connectors)}{"".join(boxes)}</svg>'''
    return RenderedAsset(
        svg.encode("utf-8"),
        "svg",
        "image/svg+xml",
        {"provider": "local-svg", "template": "flow-diagram-v1"},
    )


def render_poster(title: str, payload: dict[str, Any]) -> RenderedAsset:
    from PIL import Image, ImageDraw, ImageFont

    width, height = payload.get("width", 1024), payload.get("height", 1024)
    if (
        not isinstance(width, int)
        or not isinstance(height, int)
        or not (256 <= width <= 2048 and 256 <= height <= 2048)
    ):
        raise CreativeError(
            "invalid_content", "Poster dimensions must be between 256 and 2048 pixels."
        )
    background = payload.get("background", "#172554")
    foreground = payload.get("foreground", "#ffffff")
    if (
        not isinstance(background, str)
        or not re.fullmatch(r"#[0-9a-fA-F]{6}", background)
        or not isinstance(foreground, str)
        or not re.fullmatch(r"#[0-9a-fA-F]{6}", foreground)
    ):
        raise CreativeError(
            "invalid_content", "Poster colors must be six-digit hexadecimal values."
        )
    subtitle = payload.get("subtitle", "")
    if not isinstance(subtitle, str) or len(subtitle) > 500:
        raise CreativeError("invalid_content", "Poster subtitle must be 500 characters or fewer.")
    image = Image.new("RGB", (width, height), background)
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=max(24, width // 18))
    sub_font = ImageFont.load_default(size=max(14, width // 40))
    draw.rounded_rectangle(
        (width * 0.08, height * 0.08, width * 0.92, height * 0.92),
        radius=34,
        outline=foreground,
        width=5,
    )
    draw.multiline_text(
        (width * 0.14, height * 0.39),
        title[:180],
        font=font,
        fill=foreground,
        spacing=12,
        align="left",
    )
    if subtitle:
        draw.multiline_text(
            (width * 0.14, height * 0.7), subtitle[:500], font=sub_font, fill=foreground, spacing=8
        )
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    return RenderedAsset(
        output.getvalue(),
        "png",
        "image/png",
        {"provider": "Pillow local template", "template": "poster-card-v1"},
    )


class OpenAIImageProvider:
    """Optional OpenAI Image API adapter; only invoked after explicit gates."""

    def __init__(self, api_key: str) -> None:
        from openai import AsyncOpenAI

        self._client = AsyncOpenAI(api_key=api_key, timeout=120, max_retries=0)

    @staticmethod
    def _metadata(result: Any, model: str) -> dict[str, Any]:
        usage = getattr(result, "usage", None)
        return {
            "provider": "openai_images",
            "model": model,
            "usage": usage.model_dump(mode="json") if usage else None,
        }

    @staticmethod
    def _decode(result: Any, model: str) -> RenderedAsset:
        data = getattr(result, "data", None)
        encoded = data[0].b64_json if data else None
        if not isinstance(encoded, str) or not encoded:
            raise CreativeError(
                "provider_empty_result", "The image provider returned no image.", 502
            )
        try:
            image_bytes = base64.b64decode(encoded, validate=True)
        except ValueError:
            raise CreativeError(
                "provider_invalid_result", "The image provider returned invalid image data.", 502
            ) from None
        return RenderedAsset(
            image_bytes, "png", "image/png", OpenAIImageProvider._metadata(result, model)
        )

    async def generate(self, prompt: str, model: str) -> RenderedAsset:
        try:
            response = await self._client.images.generate(
                model=model,
                prompt=prompt,
                n=1,
                size="1024x1024",
                quality="low",
                output_format="png",
                moderation="auto",
            )
            return self._decode(response, model)
        except CreativeError:
            raise
        except Exception:
            raise CreativeError(
                "image_provider_failed",
                "The configured image provider did not complete the request.",
                502,
            ) from None

    async def edit(self, prompt: str, model: str, image: bytes, media_type: str) -> RenderedAsset:
        if media_type not in {"image/png", "image/jpeg", "image/webp"}:
            raise CreativeError(
                "image_format_unsupported", "Only PNG, JPEG, and WebP artifacts can be edited.", 415
            )
        extension = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}[media_type]
        try:
            response = await self._client.images.edit(
                model=model,
                image=(f"reference.{extension}", io.BytesIO(image), media_type),
                prompt=prompt,
                n=1,
                size="1024x1024",
                quality="low",
                output_format="png",
                moderation="auto",
            )
            return self._decode(response, model)
        except CreativeError:
            raise
        except Exception:
            raise CreativeError(
                "image_provider_failed",
                "The configured image edit provider did not complete the request.",
                502,
            ) from None

    async def close(self) -> None:
        await self._client.close()


@dataclass(frozen=True)
class ArtifactResult:
    id: str
    title: str
    kind: str
    filename: str
    media_type: str
    size_bytes: int
    sha256: str
    metadata: dict[str, Any]
    created_at: datetime

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "kind": self.kind,
            "filename": self.filename,
            "media_type": self.media_type,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
            "metadata": self.metadata,
            "created_at": self.created_at,
            "download_url": f"/api/v1/artifacts/{self.id}/download",
        }


@dataclass(frozen=True)
class MediaJobResult:
    id: str
    kind: str
    title: str
    status: str
    progress: int
    error_code: str | None
    error_message: str | None
    artifact_id: str | None
    provider_metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "title": self.title,
            "status": self.status,
            "progress": self.progress,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "artifact_id": self.artifact_id,
            "provider_metadata": self.provider_metadata,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
        }


class CreativeStudioService:
    """Async creative jobs, persistent registry, and secure local artifact storage."""

    def __init__(
        self,
        database: Database,
        settings: Settings,
        image_provider: ImageGenerationProvider | None = None,
    ) -> None:
        self.database = database
        self.settings = settings
        self.image_provider = image_provider
        self.root = settings.data_dir / "creative_artifacts"
        if self.root.is_symlink():
            raise CreativeError(
                "artifact_storage_unavailable", "Creative artifact storage is unavailable.", 500
            )
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.root.is_symlink() or not self.root.is_dir():
            raise CreativeError(
                "artifact_storage_unavailable", "Creative artifact storage is unavailable.", 500
            )
        try:
            self.root.chmod(0o700)
        except OSError:
            pass
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._payloads: dict[str, tuple[str, dict[str, Any], str | None, bool]] = {}
        self._semaphore = asyncio.Semaphore(MAX_CONCURRENT_JOBS)
        self._closed = False
        self._lock = asyncio.Lock()

    async def recover(self) -> None:
        now = datetime.now(UTC)
        with self.database.session_factory() as session:
            session.execute(
                update(CreativeMediaJob)
                .where(CreativeMediaJob.status.in_(("queued", "running")))
                .values(
                    status="failed",
                    progress=0,
                    error_code="interrupted_by_restart",
                    error_message=(
                        "The local service restarted before this task finished. "
                        "No output was retained."
                    ),
                    updated_at=now,
                    completed_at=now,
                )
            )
            session.commit()

    async def shutdown(self) -> None:
        self._closed = True
        for task in tuple(self._tasks.values()):
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks.values(), return_exceptions=True)
        if self.image_provider is not None:
            await self.image_provider.close()

    def image_provider_configured(self) -> bool:
        return bool(
            self.settings.image_generation_enabled
            and self.settings.openai_api_key
            and self.image_provider is not None
        )

    def provider_status(self) -> dict[str, Any]:
        return {
            "image_generation_enabled": self.settings.image_generation_enabled,
            "image_provider_configured": self.image_provider_configured(),
            "image_model": self.settings.image_model,
            "image_cost_disclosure": (
                "Image API usage is billed by token usage; exact totals vary by generation "
                "and are not a provider-enforced local cap. No image request is made without "
                "the backend enable flag and explicit paid-task confirmation."
            ),
            "video_generation_enabled": False,
        }

    async def create_job(
        self,
        kind: ArtifactKind,
        title: str,
        payload: dict[str, Any],
        *,
        source_artifact_id: str | None = None,
        paid_authorized: bool = False,
    ) -> MediaJobResult:
        if self._closed:
            raise CreativeError(
                "creative_service_unavailable",
                "Creative tasks are unavailable during shutdown.",
                503,
            )
        clean_title = _clean_text(title, "Title", MAX_TITLE)
        try:
            payload_size = len(
                json.dumps(
                    payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")
                ).encode("utf-8")
            )
        except (TypeError, ValueError):
            raise CreativeError(
                "invalid_content", "Creative content must be JSON-compatible."
            ) from None
        if payload_size > MAX_CONTENT_CHARS:
            raise CreativeError(
                "invalid_content", "Creative content exceeds the 250,000 byte limit."
            )
        if kind in {"image", "image_edit"}:
            configured = self.image_provider_configured() and self.image_provider is not None
            if not configured:
                raise CreativeError(
                    "media_provider_not_configured",
                    "This media provider is disabled or not configured.",
                    503,
                )
            if not paid_authorized:
                raise CreativeError(
                    "paid_media_confirmation_required",
                    "Confirm the external media data transfer and possible API charge "
                    "before starting this task.",
                    403,
                )
        if kind == "image_edit" and not source_artifact_id:
            raise CreativeError(
                "source_image_required", "Choose an existing image artifact to edit.", 422
            )
        if kind == "image_edit" and source_artifact_id:
            source_artifact = self.get_artifact(source_artifact_id)
            if source_artifact.media_type not in {"image/png", "image/jpeg", "image/webp"}:
                raise CreativeError(
                    "image_format_unsupported",
                    "Only PNG, JPEG, and WebP artifacts can be edited.",
                    415,
                )
        if kind not in {
            "markdown",
            "docx",
            "pptx",
            "xlsx",
            "pdf",
            "chart",
            "diagram",
            "poster",
            "image",
            "image_edit",
        }:
            raise CreativeError(
                "unsupported_artifact_kind", "This creative asset type is not supported.", 422
            )
        job_id = str(uuid4())
        now = datetime.now(UTC)
        row = CreativeMediaJob(
            id=job_id,
            kind=kind,
            title=clean_title,
            status="queued",
            progress=0,
            error_code=None,
            error_message=None,
            artifact_id=None,
            provider_metadata_json="{}",
            created_at=now,
            updated_at=now,
            completed_at=None,
        )
        with self.database.session_factory() as session:
            active_count = (
                session.scalar(
                    select(func.count())
                    .select_from(CreativeMediaJob)
                    .where(CreativeMediaJob.status.in_(("queued", "running")))
                )
                or 0
            )
            if active_count >= MAX_CONCURRENT_JOBS + 10:
                raise CreativeError(
                    "creative_queue_full",
                    "Creative task queue is full. Try again after current tasks finish.",
                    429,
                )
            session.add(row)
            session.commit()
        self._payloads[job_id] = (kind, payload, source_artifact_id, paid_authorized)
        task = asyncio.create_task(self._run(job_id), name=f"creative-{job_id}")
        self._tasks[job_id] = task
        task.add_done_callback(lambda _: self._tasks.pop(job_id, None))
        return self.get_job(job_id)

    def _set_job(self, job_id: str, **changes: Any) -> None:
        changes["updated_at"] = datetime.now(UTC)
        with self.database.session_factory() as session:
            session.execute(
                update(CreativeMediaJob).where(CreativeMediaJob.id == job_id).values(**changes)
            )
            session.commit()

    async def _run(self, job_id: str) -> None:
        async with self._semaphore:
            kind, payload, source_id, _paid_authorized = self._payloads[job_id]
            self._set_job(job_id, status="running", progress=5)
            try:
                if kind == "image":
                    prompt = _clean_text(payload.get("prompt"), "Image prompt", MAX_PROMPT)
                    assert self.image_provider is not None
                    asset = await self.image_provider.generate(prompt, self.settings.image_model)
                elif kind == "image_edit":
                    prompt = _clean_text(payload.get("prompt"), "Image edit prompt", MAX_PROMPT)
                    assert source_id and self.image_provider is not None
                    source = self.get_artifact(source_id)
                    source_bytes = self.read_artifact(source.id)
                    asset = await self.image_provider.edit(
                        prompt, self.settings.image_model, source_bytes, source.media_type
                    )

                else:
                    generators: dict[str, Callable[[str, dict[str, Any]], RenderedAsset]] = {
                        "markdown": render_markdown,
                        "docx": render_docx,
                        "pptx": render_pptx,
                        "xlsx": render_xlsx,
                        "pdf": render_pdf,
                        "chart": render_chart,
                        "diagram": render_diagram,
                        "poster": render_poster,
                    }
                    asset = await asyncio.to_thread(
                        generators[kind], self._job_title(job_id), payload
                    )
                if not asset.data or len(asset.data) > self.settings.creative_max_artifact_bytes:
                    raise CreativeError(
                        "artifact_size_limit",
                        "Generated output is empty or exceeds the configured artifact-size limit.",
                        413,
                    )
                if kind in {"image", "image_edit"}:
                    _validate_raster(asset.data, asset.media_type)
                artifact = await asyncio.to_thread(
                    self._store_artifact, job_id, kind, self._job_title(job_id), asset
                )
                self._set_job(
                    job_id,
                    status="succeeded",
                    progress=100,
                    artifact_id=artifact.id,
                    provider_metadata_json=json.dumps(
                        asset.provider_metadata, separators=(",", ":"), ensure_ascii=True
                    ),
                    completed_at=datetime.now(UTC),
                )
            except asyncio.CancelledError:
                self._set_job(
                    job_id,
                    status="canceled",
                    progress=0,
                    error_code="job_canceled",
                    error_message="Creative task canceled before completion.",
                    completed_at=datetime.now(UTC),
                )
                raise
            except CreativeError as exc:
                self._set_job(
                    job_id,
                    status="failed",
                    progress=0,
                    error_code=exc.code,
                    error_message=exc.message[:300],
                    completed_at=datetime.now(UTC),
                )
            except Exception:
                self._set_job(
                    job_id,
                    status="failed",
                    progress=0,
                    error_code="generation_failed",
                    error_message="The creative task failed. No downloadable artifact was created.",
                    completed_at=datetime.now(UTC),
                )
            finally:
                self._payloads.pop(job_id, None)

    def _job_title(self, job_id: str) -> str:
        with self.database.session_factory() as session:
            job = session.get(CreativeMediaJob, job_id)
            if job is None:
                raise CreativeError("job_not_found", "Creative task was not found.", 404)
            return job.title

    def _store_artifact(
        self, job_id: str, kind: str, title: str, asset: RenderedAsset
    ) -> ArtifactResult:
        artifact_id = str(uuid4())
        extension = asset.extension.lower()
        if not re.fullmatch(r"[a-z0-9]{1,8}", extension):
            raise CreativeError(
                "invalid_artifact_format", "The generated file format is not accepted.", 500
            )
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:48] or "asset"
        filename = f"{slug}-{artifact_id[:8]}.{extension}"
        path = self.root / f"{artifact_id}.{extension}"
        if path.exists() or path.is_symlink():
            raise CreativeError(
                "artifact_storage_conflict", "Artifact storage could not be safely updated.", 500
            )
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.root, prefix=".tmp-", delete=False) as output:
                temporary = Path(output.name)
                os.chmod(temporary, 0o600)
                output.write(asset.data)
                output.flush()
                os.fsync(output.fileno())
            temporary.replace(path)
            now = datetime.now(UTC)
            artifact = CreativeArtifact(
                id=artifact_id,
                title=title,
                kind=kind,
                filename=filename,
                media_type=asset.media_type,
                size_bytes=len(asset.data),
                sha256=hashlib.sha256(asset.data).hexdigest(),
                metadata_json=json.dumps(
                    asset.provider_metadata, separators=(",", ":"), ensure_ascii=True
                ),
                created_at=now,
            )
            with self.database.session_factory() as session:
                session.add(artifact)
                session.commit()
                session.refresh(artifact)
                result = _artifact_result(artifact)
            return result
        except Exception:
            path.unlink(missing_ok=True)
            raise
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)

    def list_artifacts(self, limit: int = 100, offset: int = 0) -> list[ArtifactResult]:
        with self.database.session_factory() as session:
            rows = session.scalars(
                select(CreativeArtifact)
                .order_by(CreativeArtifact.created_at.desc(), CreativeArtifact.id)
                .offset(offset)
                .limit(limit)
            ).all()
            return [_artifact_result(row) for row in rows]

    def get_artifact(self, artifact_id: str) -> ArtifactResult:
        with self.database.session_factory() as session:
            row = session.get(CreativeArtifact, artifact_id)
            if row is None:
                raise CreativeError("artifact_not_found", "Artifact was not found.", 404)
            return _artifact_result(row)

    def read_artifact(self, artifact_id: str) -> bytes:
        artifact = self.get_artifact(artifact_id)
        suffix = Path(artifact.filename).suffix.lower().lstrip(".")
        path = self.root / f"{artifact.id}.{suffix}"
        if path.is_symlink() or not path.is_file():
            raise CreativeError("artifact_missing", "Artifact bytes are not available.", 404)
        data = path.read_bytes()
        if len(data) != artifact.size_bytes or hashlib.sha256(data).hexdigest() != artifact.sha256:
            raise CreativeError(
                "artifact_integrity_failed", "Artifact integrity check failed.", 500
            )
        return data

    def delete_artifact(self, artifact_id: str) -> None:
        artifact = self.get_artifact(artifact_id)
        suffix = Path(artifact.filename).suffix.lower().lstrip(".")
        path = self.root / f"{artifact.id}.{suffix}"
        if path.is_symlink():
            raise CreativeError(
                "artifact_storage_unsafe", "Artifact storage could not be safely opened.", 500
            )
        path.unlink(missing_ok=True)
        with self.database.session_factory() as session:
            row = session.get(CreativeArtifact, artifact_id)
            if row:
                session.delete(row)
                session.commit()

    def get_job(self, job_id: str) -> MediaJobResult:
        with self.database.session_factory() as session:
            row = session.get(CreativeMediaJob, job_id)
            if row is None:
                raise CreativeError("job_not_found", "Creative task was not found.", 404)
            return _job_result(row)

    def list_jobs(self, limit: int = 50) -> list[MediaJobResult]:
        with self.database.session_factory() as session:
            rows = session.scalars(
                select(CreativeMediaJob).order_by(CreativeMediaJob.created_at.desc()).limit(limit)
            ).all()
            return [_job_result(row) for row in rows]

    async def cancel_job(self, job_id: str) -> MediaJobResult:
        job = self.get_job(job_id)
        if job.status in {"succeeded", "failed", "canceled"}:
            return job
        task = self._tasks.get(job_id)
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        current = self.get_job(job_id)
        if current.status in {"queued", "running"}:
            self._set_job(
                job_id,
                status="canceled",
                progress=0,
                error_code="job_canceled",
                error_message="Creative task canceled before completion.",
                completed_at=datetime.now(UTC),
            )
        return self.get_job(job_id)


def _validate_raster(data: bytes, media_type: str) -> None:
    from PIL import Image

    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
            if image.format not in {"PNG", "JPEG", "WEBP"}:
                raise ValueError("unsupported format")
    except Exception:
        raise CreativeError(
            "provider_invalid_result", "Image output is not a valid PNG, JPEG, or WebP file.", 502
        ) from None
    expected = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
    with Image.open(io.BytesIO(data)) as image:
        if expected.get(image.format or "") != media_type:
            raise CreativeError(
                "provider_invalid_result",
                "Image output format does not match its declared media type.",
                502,
            )


def _metadata_json(value: str) -> dict[str, Any]:
    try:
        parsed = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _artifact_result(row: CreativeArtifact) -> ArtifactResult:
    return ArtifactResult(
        row.id,
        row.title,
        row.kind,
        row.filename,
        row.media_type,
        row.size_bytes,
        row.sha256,
        _metadata_json(row.metadata_json),
        row.created_at,
    )


def _job_result(row: CreativeMediaJob) -> MediaJobResult:
    return MediaJobResult(
        row.id,
        row.kind,
        row.title,
        row.status,
        row.progress,
        row.error_code,
        row.error_message,
        row.artifact_id,
        _metadata_json(row.provider_metadata_json),
        row.created_at,
        row.updated_at,
        row.completed_at,
    )
