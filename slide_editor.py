"""Safe, non-destructive editing primitives for Tez Slayd PowerPoint files.

The editor intentionally changes only text-frame contents and slide order. Existing
shape geometry, theme masters, images, charts, tables and other relationships remain
owned by python-pptx and are preserved unless a user explicitly removes a slide.
"""
from __future__ import annotations

from io import BytesIO
from typing import Any, Iterable

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Inches

MAX_EDITOR_FILE_BYTES = 25 * 1024 * 1024
MIN_EDITOR_SLIDES = 10
MAX_EDITOR_SLIDES = 25
MAX_SHAPE_TEXT_CHARS = 5000
MAX_NEW_SLIDES_PER_SAVE = 5


class SlideEditorError(ValueError):
    """A user-facing validation error from the online slide editor."""


def _load_presentation(data: bytes) -> Presentation:
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise SlideEditorError("PowerPoint fayli bo‘sh yoki noto‘g‘ri.")
    if len(data) > MAX_EDITOR_FILE_BYTES:
        raise SlideEditorError("PowerPoint fayli 25 MB dan katta.")
    if not bytes(data).startswith(b"PK"):
        raise SlideEditorError("Faqat haqiqiy .pptx faylini tahrirlash mumkin.")
    try:
        return Presentation(BytesIO(data))
    except Exception as exc:
        raise SlideEditorError("PowerPoint faylini ochib bo‘lmadi.") from exc


def _shape_kind(shape: Any) -> str:
    if getattr(shape, "has_table", False):
        return "table"
    if getattr(shape, "has_chart", False):
        return "chart"
    if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
        return "image"
    if getattr(shape, "has_text_frame", False):
        return "text"
    return "shape"


def inspect_presentation(data: bytes) -> dict[str, Any]:
    """Return a bounded JSON-safe view of slides and editable text shapes."""
    prs = _load_presentation(data)
    if not MIN_EDITOR_SLIDES <= len(prs.slides) <= MAX_EDITOR_SLIDES:
        raise SlideEditorError(
            f"Tahrirlash uchun slaydlar soni {MIN_EDITOR_SLIDES}–{MAX_EDITOR_SLIDES} oralig‘ida bo‘lishi kerak."
        )

    slides: list[dict[str, Any]] = []
    for slide_index, slide in enumerate(prs.slides):
        shapes: list[dict[str, Any]] = []
        for shape in slide.shapes:
            raw_text = shape.text_frame.text if getattr(shape, "has_text_frame", False) else ""
            text_truncated = len(raw_text) > MAX_SHAPE_TEXT_CHARS
            text = raw_text[:MAX_SHAPE_TEXT_CHARS]
            shapes.append({
                "id": int(shape.shape_id),
                "kind": _shape_kind(shape),
                "name": str(shape.name)[:120],
                "text": text,
                "text_truncated": text_truncated,
                "editable": bool(
                    getattr(shape, "has_text_frame", False)
                    and text.strip()
                    and not text_truncated
                ),
                "left": int(shape.left),
                "top": int(shape.top),
                "width": int(shape.width),
                "height": int(shape.height),
            })
        slides.append({"index": slide_index, "shapes": shapes})
    return {
        "slide_count": len(prs.slides),
        "width": int(prs.slide_width),
        "height": int(prs.slide_height),
        "aspect_ratio": round(prs.slide_width / prs.slide_height, 4) if prs.slide_height else None,
        "slides": slides,
    }


def _set_shape_text(shape: Any, value: str) -> None:
    """Replace visible text while retaining the shape, first-run styling and geometry."""
    if not getattr(shape, "has_text_frame", False):
        raise SlideEditorError("Tanlangan obyekt matn maydoni emas.")
    if len(value) > MAX_SHAPE_TEXT_CHARS:
        raise SlideEditorError(f"Matn {MAX_SHAPE_TEXT_CHARS} belgidan oshmasligi kerak.")

    text_frame = shape.text_frame
    if not text_frame.paragraphs:
        paragraph = text_frame.add_paragraph()
    else:
        paragraph = text_frame.paragraphs[0]

    # Keep the first paragraph and first run as the formatting anchor. Removing
    # only redundant run/paragraph XML leaves shape position, size and theme intact.
    for extra_paragraph in list(text_frame.paragraphs[1:]):
        text_frame._txBody.remove(extra_paragraph._p)

    if paragraph.runs:
        anchor = paragraph.runs[0]
    else:
        anchor = paragraph.add_run()
    for extra_run in list(paragraph.runs[1:]):
        paragraph._p.remove(extra_run._r)
    anchor.text = value


def _reorder_slides(prs: Presentation, order: list[int], original_slide_count: int | None = None) -> None:
    current = list(prs.slides._sldIdLst)
    original_count = len(current) if original_slide_count is None else original_slide_count
    if original_count < 0 or original_count > len(current):
        raise SlideEditorError("Slaydlar tartibi noto‘g‘ri.")
    if len(order) != original_count or sorted(order) != list(range(original_count)):
        raise SlideEditorError("Slaydlar tartibi noto‘g‘ri.")
    # New slides are appended after the original slides. Reorder only the
    # original survivors, leaving newly inserted slides at the end.
    nodes = [current[index] for index in order] + current[original_count:]
    slide_id_list = prs.slides._sldIdLst
    for node in list(slide_id_list):
        slide_id_list.remove(node)
    for node in nodes:
        slide_id_list.append(node)


def _delete_slides(prs: Presentation, indices: Iterable[int]) -> None:
    targets = sorted(set(indices), reverse=True)
    if any(isinstance(index, bool) or not isinstance(index, int) for index in targets):
        raise SlideEditorError("O‘chiriladigan slayd raqami noto‘g‘ri.")
    if any(index < 0 or index >= len(prs.slides) for index in targets):
        raise SlideEditorError("O‘chiriladigan slayd topilmadi.")
    if len(prs.slides) - len(targets) < 1:
        raise SlideEditorError("Taqdimotda kamida bitta slayd qolishi kerak.")

    slide_id_list = prs.slides._sldIdLst
    for index in targets:
        slide_id = slide_id_list[index]
        relationship_id = slide_id.rId
        slide_id_list.remove(slide_id)
        prs.part.drop_rel(relationship_id)


def _add_slide(prs: Presentation, title: str, body: str) -> None:
    if len(title) > 300 or len(body) > MAX_SHAPE_TEXT_CHARS:
        raise SlideEditorError("Yangi slayd matni belgilangan hajmdan oshdi.")

    # Prefer a native title/content layout from the existing presentation.
    layout = None
    for candidate in prs.slide_layouts:
        placeholder_types = {placeholder.placeholder_format.type for placeholder in candidate.placeholders}
        if any(int(kind) == 1 for kind in placeholder_types) and any(int(kind) == 2 for kind in placeholder_types):
            layout = candidate
            break
    if layout is None:
        layout = prs.slide_layouts[6] if len(prs.slide_layouts) > 6 else prs.slide_layouts[0]

    slide = prs.slides.add_slide(layout)
    title_placeholder = slide.shapes.title
    if title_placeholder is not None:
        _set_shape_text(title_placeholder, title)
    else:
        title_box = slide.shapes.add_textbox(Inches(0.7), Inches(0.55), prs.slide_width - Inches(1.4), Inches(1.1))
        _set_shape_text(title_box, title)

    body_placeholder = next(
        (shape for shape in slide.placeholders if shape != title_placeholder and getattr(shape, "has_text_frame", False)),
        None,
    )
    if body_placeholder is not None:
        _set_shape_text(body_placeholder, body)
    else:
        body_box = slide.shapes.add_textbox(Inches(0.8), Inches(1.9), prs.slide_width - Inches(1.6), prs.slide_height - Inches(2.5))
        _set_shape_text(body_box, body)


def apply_presentation_edits(data: bytes, payload: dict[str, Any]) -> bytes:
    """Apply validated text edits, slide deletion/reordering and new slides."""
    if not isinstance(payload, dict):
        raise SlideEditorError("Tahrirlash ma’lumotlari noto‘g‘ri.")
    prs = _load_presentation(data)
    initial_count = len(prs.slides)
    if not MIN_EDITOR_SLIDES <= initial_count <= MAX_EDITOR_SLIDES:
        raise SlideEditorError(
            f"Tahrirlash uchun slaydlar soni {MIN_EDITOR_SLIDES}–{MAX_EDITOR_SLIDES} oralig‘ida bo‘lishi kerak."
        )

    updates = payload.get("text_updates", [])
    deletes = payload.get("delete_slide_indices", [])
    new_slides = payload.get("new_slides", [])
    order = payload.get("slide_order")

    if not isinstance(updates, list) or len(updates) > 500:
        raise SlideEditorError("Matn o‘zgarishlari ro‘yxati noto‘g‘ri.")
    if not isinstance(deletes, list) or len(deletes) > initial_count:
        raise SlideEditorError("O‘chirish ro‘yxati noto‘g‘ri.")
    if not isinstance(new_slides, list) or len(new_slides) > MAX_NEW_SLIDES_PER_SAVE:
        raise SlideEditorError(f"Bir saqlashda ko‘pi bilan {MAX_NEW_SLIDES_PER_SAVE} ta yangi slayd qo‘shish mumkin.")
    if order is not None and not isinstance(order, list):
        raise SlideEditorError("Slaydlar tartibi ro‘yxat ko‘rinishida bo‘lishi kerak.")

    # Apply text updates against the original slide indexes before any structural edits.
    for update in updates:
        if not isinstance(update, dict):
            raise SlideEditorError("Matn o‘zgarishi noto‘g‘ri formatda.")
        slide_index = update.get("slide_index")
        shape_id = update.get("shape_id")
        value = update.get("text")
        if isinstance(slide_index, bool) or not isinstance(slide_index, int) or not 0 <= slide_index < initial_count:
            raise SlideEditorError("Matn kiritilgan slayd topilmadi.")
        if isinstance(shape_id, bool) or not isinstance(shape_id, int):
            raise SlideEditorError("Matn maydoni identifikatori noto‘g‘ri.")
        if not isinstance(value, str):
            raise SlideEditorError("Slayd matni satr bo‘lishi kerak.")
        slide = prs.slides[slide_index]
        shape = next((item for item in slide.shapes if int(item.shape_id) == shape_id), None)
        if shape is None:
            raise SlideEditorError("Tahrirlanadigan matn maydoni topilmadi.")
        if not getattr(shape, "has_text_frame", False):
            raise SlideEditorError("Tanlangan obyekt matn maydoni emas.")
        if len(shape.text_frame.text) > MAX_SHAPE_TEXT_CHARS:
            raise SlideEditorError(
                "Ushbu matn maydoni 5 000 belgidan uzun; asl matn yo‘qolmasligi uchun uni muharrirda almashtirib bo‘lmaydi."
            )
        _set_shape_text(shape, value)

    # Add first so python-pptx allocates fresh slide part names before any
    # original slide relationship is dropped. Deleting first can cause duplicate
    # ppt/slides/slideN.xml ZIP entries when a new slide reuses a removed part name.
    for item in new_slides:
        if not isinstance(item, dict):
            raise SlideEditorError("Yangi slayd ma’lumoti noto‘g‘ri.")
        title = item.get("title", "")
        body = item.get("body", "")
        if not isinstance(title, str) or not isinstance(body, str) or not title.strip():
            raise SlideEditorError("Yangi slayd sarlavhasi kiritilishi shart.")
        _add_slide(prs, title.strip(), body)

    if deletes:
        _delete_slides(prs, deletes)

    if order is not None:
        _reorder_slides(prs, order, original_slide_count=len(prs.slides) - len(new_slides))

    if not 1 <= len(prs.slides) <= MAX_EDITOR_SLIDES:
        raise SlideEditorError(f"Yakuniy taqdimot 1–{MAX_EDITOR_SLIDES} slayd oralig‘ida bo‘lishi kerak.")

    final_count = len(prs.slides)
    if not MIN_EDITOR_SLIDES <= final_count <= MAX_EDITOR_SLIDES:
        raise SlideEditorError(
            f"Saqlangan taqdimot {MIN_EDITOR_SLIDES}–{MAX_EDITOR_SLIDES} slayd oralig‘ida bo‘lishi kerak."
        )

    output = BytesIO()
    prs.save(output)
    result = output.getvalue()
    # Re-open the archive to catch malformed package output before it is delivered.
    _load_presentation(result)
    return result
