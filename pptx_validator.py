"""Pre-delivery integrity checks for generated PowerPoint files."""
from __future__ import annotations

import re
import zipfile
from io import BytesIO

from pptx import Presentation


UNRESOLVED_MARKER = re.compile(r"\{\{\s*[^{}]+?\s*\}\}")


def _iter_text(presentation) -> list[str]:
    chunks: list[str] = []

    def visit(shapes) -> None:
        for shape in shapes:
            if getattr(shape, "has_text_frame", False):
                chunks.append(shape.text)
            if getattr(shape, "has_table", False):
                chunks.extend(
                    cell.text
                    for row in shape.table.rows
                    for cell in row.cells
                )
            if getattr(shape, "shape_type", None) == 6:
                visit(shape.shapes)

    for slide in presentation.slides:
        visit(slide.shapes)
    return chunks


def validate_pptx_bytes(payload: bytes, expected_slide_count: int | None = None) -> dict:
    """Validate the ZIP package, python-pptx readability, slide count and markers.

    Raises ValueError with a user-safe explanation if the document must not be sent.
    """
    if not isinstance(payload, (bytes, bytearray)) or len(payload) < 128:
        raise ValueError("PowerPoint fayli bo‘sh yoki juda kichik.")

    try:
        with zipfile.ZipFile(BytesIO(payload), "r") as archive:
            bad_member = archive.testzip()
            if bad_member is not None:
                raise ValueError(f"PowerPoint arxivi buzilgan: {bad_member}.")
            names = set(archive.namelist())
            required = {"[Content_Types].xml", "ppt/presentation.xml"}
            missing = required - names
            if missing:
                raise ValueError("PowerPoint tuzilmasi to‘liq emas.")
    except zipfile.BadZipFile as exc:
        raise ValueError("PowerPoint fayli ZIP/PPTX formatida yaroqsiz.") from exc

    try:
        presentation = Presentation(BytesIO(payload))
    except Exception as exc:
        raise ValueError("PowerPoint faylini ochib bo‘lmadi; shablon yoki hujjat buzilgan.") from exc

    actual_count = len(presentation.slides)
    if actual_count < 1:
        raise ValueError("PowerPoint ichida birorta ham slayd yo‘q.")
    if expected_slide_count is not None and actual_count != expected_slide_count:
        raise ValueError(
            f"Slaydlar soni mos emas: {actual_count} ta, kutilgani {expected_slide_count} ta."
        )

    unresolved = sorted({
        marker
        for text in _iter_text(presentation)
        for marker in UNRESOLVED_MARKER.findall(text)
    })
    if unresolved:
        preview = ", ".join(unresolved[:5])
        raise ValueError(f"Shablondagi almashtirilmagan belgilar topildi: {preview}")

    return {
        "valid": True,
        "slide_count": actual_count,
        "file_size_bytes": len(payload),
        "unresolved_markers": 0,
    }
