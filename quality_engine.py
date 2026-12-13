"""PowerPoint text-fit and slide-boundary quality checks.

This module intentionally uses only python-pptx and the Python standard library so
it remains lightweight on Alwaysdata. It does not render slides; it estimates text
fit from shape geometry and asks PowerPoint to fit text to its existing box.
"""
from __future__ import annotations

import logging
import math
from dataclasses import asdict, dataclass
from typing import Iterable

from pptx.enum.text import MSO_AUTO_SIZE
from pptx.enum.shapes import MSO_SHAPE_TYPE

import re

logger = logging.getLogger("tez-slayd.quality")

EMU_PER_INCH = 914400
EMU_PER_POINT = 12700
DEFAULT_FONT_PT = 18.0
MIN_FONT_PT = 8.5
CHAR_WIDTH_FACTOR = 0.53
LINE_HEIGHT_FACTOR = 1.2

MIN_SLIDE_WORDS = 45
RICH_SLIDE_CHAR_MIN = 350
RICH_SLIDE_CHAR_MAX = 650


def assess_slide_content(slides: Iterable[dict]) -> dict:
    """Detect shallow text and consecutive repeated layouts for repair passes."""
    slides = list(slides)
    issues: list[str] = []
    slide_reports: list[dict] = []
    previous_layout = None
    repeated_layout_run = 0
    for index, slide in enumerate(slides, start=1):
        if not isinstance(slide, dict):
            slide = {}
        text_parts = [
            str(slide.get("title") or ""),
            str(slide.get("subtitle") or slide.get("lead") or slide.get("key_message") or ""),
            str(slide.get("body") or ""),
        ]
        for key in ("bullets", "cards", "steps", "events"):
            value = slide.get(key)
            if isinstance(value, list):
                text_parts.extend(str(item) if not isinstance(item, dict) else " ".join(
                    str(part) for part in item.values()
                ) for item in value)
        text = " ".join(text_parts)
        words = len(re.findall(r"[\wʻ’'-]+", text, flags=re.UNICODE))
        chars = len(text.strip())
        layout = str(slide.get("layout") or slide.get("layout_intent") or slide.get("visual_type") or "content")
        if isinstance(slide.get("layout_intent"), dict):
            layout = str(slide["layout_intent"].get("semantic_archetype") or layout)
        if layout == previous_layout:
            repeated_layout_run += 1
        else:
            repeated_layout_run = 1
        previous_layout = layout
        max_words = slide.get("max_words")
        overflow_policy = str(slide.get("overflow_policy") or "reject")
        capacity_ratio = (
            words / max_words
            if isinstance(max_words, int) and not isinstance(max_words, bool) and max_words > 0
            else None
        )
        over_capacity = bool(
            capacity_ratio is not None
            and (capacity_ratio > 1.25 or overflow_policy == "report")
        )
        exempt_layouts = {
            "title", "cover", "hero", "thanks", "agenda", "introduction",
            "conclusion", "references", "table", "data_table", "chart",
            "image", "visual_story", "comparison", "two_column", "process",
            "timeline", "quote", "single_focus",
        }
        structural_roles = {
            "cover", "title", "agenda", "introduction", "conclusion",
            "references", "thanks",
        }
        role = str(slide.get("role") or "").strip().casefold()
        structural_positions = {
            1, 2, 3, max(1, len(slides) - 2),
            max(1, len(slides) - 1), len(slides),
        }
        exempt_from_minimum = (
            index in structural_positions
            or layout.casefold() in exempt_layouts
            or role in structural_roles
        )
        shallow = words < MIN_SLIDE_WORDS and not exempt_from_minimum
        repeated = repeated_layout_run >= 3
        if over_capacity:
            issues.append(
                f"{index}-slayd matni sig'imdan oshdi: {words}/{max_words} so'z "
                f"(capacity_ratio={capacity_ratio:.2f}); mazmunni qisqartirish shart."
            )
        if shallow:
            issues.append(f"{index}-slayd juda qisqa: {words} ta so‘z (kamida {MIN_SLIDE_WORDS}).")
        if repeated:
            issues.append(f"{index}-slayd bilan ketma-ket 3 slaydda layout '{layout}' takrorlandi.")
        slide_reports.append({
            "slide": index,
            "word_count": words,
            "character_count": chars,
            "layout": layout,
            "shallow": shallow,
            "repeated_layout": repeated,
            "max_words": max_words if isinstance(max_words, int) else None,
            "capacity_ratio": round(capacity_ratio, 3) if capacity_ratio is not None else None,
            "over_capacity": over_capacity,
        })
    needs_repair = bool(issues)
    return {"needs_repair": needs_repair, "issues": issues, "slides": slide_reports}


_GENERIC_COMPARISON_HEADINGS = {
    "1-qism", "2-qism", "part 1", "part 2", "1-variant", "2-variant",
    "variant 1", "variant 2", "qism 1", "qism 2", "column 1", "column 2",
    "ustun 1", "ustun 2",
}


def is_generic_comparison_heading(value: object) -> bool:
    """Identify placeholder headings that do not describe a comparison side."""
    normalized = re.sub(r"\s+", " ", str(value or "").casefold()).strip(" .:–—-")
    return normalized in _GENERIC_COMPARISON_HEADINGS or bool(
        re.fullmatch(r"(?:part|qism|section|variant|column|ustun)\s*[-:#]?\s*[12]", normalized)
        or re.fullmatch(r"[12]\s*[-:#]?\s*(?:part|qism|section|variant|column|ustun)", normalized)
    )


def comparison_heading_from_content(body: object = "", bullets: Iterable[object] = ()) -> str:
    """Derive a concise, topic-specific column heading from its own content."""
    source = str(body or "").strip()
    if not source:
        source = next((str(value).strip() for value in bullets if str(value).strip()), "")
    source = re.sub(r"^\s*(?:[-*•]\s*|\d+[.)]\s*)", "", source)
    source = re.split(r"[.!?;:\n]", source, maxsplit=1)[0].strip(" ,—–-")
    heading = " ".join(source.split()[:7]).strip()
    if len(heading) > 58:
        heading = heading[:58].rsplit(" ", 1)[0].rstrip(" ,;:")
    return heading[:1].upper() + heading[1:] if heading else ""


def repair_prompt(topic: str, slide: dict | None = None, issues: Iterable[str] = ()) -> str:
    """Build a bounded Gemini repair instruction for capacity, shallow or repeated slides."""
    slide_text = ""
    if isinstance(slide, dict):
        slide_text = str(slide.get("title") or slide.get("slide_id") or "")
    issue_list = [str(item) for item in issues]
    reason = " ".join(issue_list).strip()
    capacity_overflow = any("sig'imdan oshdi" in item.casefold() for item in issue_list)
    comparison_instruction = (
        "Taqqoslash slaydida har ikki ustunga mazmunni aniq ifodalovchi, mavzuga xos sarlavha ber; "
        "‘1-qism’, ‘2-qism’, ‘Part 1’, ‘Part 2’ yoki ‘1-variant’ kabi qoliplarni ishlatma. "
        if isinstance(slide, dict) and str(slide.get("visual_type") or "").casefold() == "comparison"
        else ""
    )
    instruction = (
        "SIG'IM OSHGAN: matnni qisqartir, takrorlarni olib tashla, faqat asosiy dalil va xulosani saqla; "
        "max_words chegarasidan va 1.25 capacity_ratio dan oshirma. Yangi tafsilot qo'shma. "
        if capacity_overflow else
        "Bu slaydni yuqori zichlikka ko'tarib, 350–650 belgiga yaqin boyit: "
        "15–25 so‘zlik lead/subtitle, 4 yoki 5 ta mazmunli band va aniq dalil qo'sh. "
    )
    return (
        f"Mavzu: {topic}. "
        f"{('Slayd: ' + slide_text + '. ') if slide_text else ''}"
        f"{('Muammo: ' + reason + '. ') if reason else ''}"
        + comparison_instruction
        + instruction
        + "Umumiy/suvli gaplarni olib tashla va avvalgi slayd layoutidan boshqa layout tanla. "
        "Faqat JSON qaytar."
    )


@dataclass
class QualityReport:
    slides_checked: int = 0
    shapes_checked: int = 0
    text_shapes_checked: int = 0
    text_shapes_adjusted: int = 0
    text_shapes_at_minimum: int = 0
    text_overflows: int = 0
    min_font_violations: int = 0
    out_of_bounds_shapes: int = 0
    near_bounds_shapes: int = 0
    warnings: list[str] | None = None
    overflow_shapes: list[str] | None = None
    out_of_bounds: list[str] | None = None
    near_bounds: list[str] | None = None

    def to_dict(self) -> dict:
        result = asdict(self)
        for key in ("warnings", "overflow_shapes", "out_of_bounds", "near_bounds"):
            result[key] = result[key] or []
        return result


def _shape_children(shape):
    if getattr(shape, "shape_type", None) == MSO_SHAPE_TYPE.GROUP:
        yield from shape.shapes


def _iter_shapes(shapes):
    for shape in shapes:
        yield shape
        yield from _iter_shapes(_shape_children(shape))


def _frame_text(frame) -> str:
    return "\n".join(paragraph.text for paragraph in frame.paragraphs).strip()


def _font_size_pt(frame) -> float:
    sizes = [
        run.font.size.pt
        for paragraph in frame.paragraphs
        for run in paragraph.runs
        if run.font.size is not None
    ]
    return max(sizes, default=DEFAULT_FONT_PT)


def _wrapped_line_count(text: str, chars_per_line: int) -> int:
    """Estimate wrapped lines without splitting words where possible."""
    if not text:
        return 0
    total = 0
    for paragraph in text.splitlines() or [text]:
        words = paragraph.split()
        if not words:
            total += 1
            continue
        lines = 1
        used = 0
        for word in words:
            length = len(word)
            if used == 0:
                used = length
            elif used + 1 + length <= chars_per_line:
                used += 1 + length
            else:
                lines += max(1, math.ceil(length / chars_per_line))
                used = length % chars_per_line or chars_per_line
        total += lines
    return max(1, total)


def _estimate_required_height_pt(frame, font_size: float, width_emu: int) -> float:
    left = int(frame.margin_left or 0)
    right = int(frame.margin_right or 0)
    width_pt = max(12.0, (width_emu - left - right) / EMU_PER_POINT)
    chars_per_line = max(4, int(width_pt / max(1.0, font_size * CHAR_WIDTH_FACTOR)))
    lines = _wrapped_line_count(_frame_text(frame), chars_per_line)
    paragraph_count = max(1, len(frame.paragraphs))
    spacing_pt = 0.0
    for paragraph in frame.paragraphs:
        for spacing in (paragraph.space_before, paragraph.space_after):
            if spacing is not None:
                spacing_pt += spacing.pt
    return lines * font_size * LINE_HEIGHT_FACTOR + spacing_pt


def _scale_frame_font_size(frame, factor: float) -> None:
    """Scale explicit run sizes proportionally, preserving mixed typography."""
    from pptx.util import Pt

    for paragraph in frame.paragraphs:
        for run in paragraph.runs:
            if run.font.size is not None:
                run.font.size = Pt(max(MIN_FONT_PT, run.font.size.pt * factor))


def _fit_frame(shape, frame, report: QualityReport) -> None:
    # Every text frame, including an empty placeholder, receives native fit mode.
    try:
        frame.word_wrap = True
        frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    except (AttributeError, ValueError):
        pass
    report.text_shapes_checked += 1
    text = _frame_text(frame)
    if not text or shape.width <= 0 or shape.height <= 0:
        return
    explicit_sizes = [
        run.font.size.pt
        for paragraph in frame.paragraphs
        for run in paragraph.runs
        if run.font.size is not None
    ]
    original_size = max(explicit_sizes, default=DEFAULT_FONT_PT)
    top = int(frame.margin_top or 0)
    bottom = int(frame.margin_bottom or 0)
    height_pt = max(8.0, (shape.height - top - bottom) / EMU_PER_POINT)
    required = _estimate_required_height_pt(frame, original_size, shape.width)

    # Do not overwrite theme/placeholder typography when the template inherits
    # font sizes. Native PowerPoint autofit remains enabled as a safe fallback.
    if explicit_sizes and required > height_pt * 0.94:
        factor = max(MIN_FONT_PT / original_size, (height_pt * 0.94 / required))
        if factor < 0.99:
            _scale_frame_font_size(frame, factor)
            report.text_shapes_adjusted += 1
            if min(run.font.size.pt for paragraph in frame.paragraphs for run in paragraph.runs
                   if run.font.size is not None) <= MIN_FONT_PT + 0.05:
                report.text_shapes_at_minimum += 1
            logger.debug(
                "Text fit adjusted: shape=%s from %.1fpt by factor %.2f",
                shape.name, original_size, factor,
            )

    final_size = min(original_size, _font_size_pt(frame))
    final_required = _estimate_required_height_pt(frame, final_size, shape.width)
    if final_required > height_pt:
        report.text_overflows += 1
        report.overflow_shapes = report.overflow_shapes or []
        report.overflow_shapes.append(shape.name)
        report.warnings = report.warnings or []
        report.warnings.append(
            f"{shape.name}: matn sig‘imi oshgan ({final_required:.0f}pt / {height_pt:.0f}pt)."
        )
        if final_size <= MIN_FONT_PT + 0.05:
            report.min_font_violations += 1


def _check_bounds(shape, slide_width: int, slide_height: int, report: QualityReport, slide_no: int) -> None:
    if shape.width <= 0 or shape.height <= 0:
        return
    left, top = int(shape.left), int(shape.top)
    right, bottom = left + int(shape.width), top + int(shape.height)
    label = f"{slide_no}-slayd: {shape.name}"
    if left < 0 or top < 0 or right > slide_width or bottom > slide_height:
        report.out_of_bounds_shapes += 1
        report.out_of_bounds = report.out_of_bounds or []
        report.out_of_bounds.append(label)
        report.warnings = report.warnings or []
        report.warnings.append(f"{label}: obyekt slayd chegarasidan chiqib ketgan.")
        return
    # Flag valid objects with less than 0.02in breathing room to an edge.
    edge_margin = int(0.02 * EMU_PER_INCH)
    if min(left, top, slide_width - right, slide_height - bottom) <= edge_margin:
        report.near_bounds_shapes += 1
        report.near_bounds = report.near_bounds or []
        report.near_bounds.append(label)


def apply_quality_pass(presentation, *, strict: bool = False) -> dict:
    """Fit text frames and report elements extending beyond slide boundaries.

    The pass is safe to run on existing templates: it does not move, recolor,
    resize, or delete design elements. It only reduces overflowing text and
    enables PowerPoint's native text-to-shape fitting mode.
    """
    report = QualityReport(warnings=[])
    slide_width = presentation.slide_width
    slide_height = presentation.slide_height

    for slide_no, slide in enumerate(presentation.slides, start=1):
        report.slides_checked += 1
        # Group-child coordinates are relative to their parent group, so only
        # top-level shapes are checked against full-slide boundaries.
        for shape in slide.shapes:
            report.shapes_checked += 1
            _check_bounds(shape, slide_width, slide_height, report, slide_no)
        for shape in _iter_shapes(slide.shapes):
            if getattr(shape, "has_text_frame", False):
                _fit_frame(shape, shape.text_frame, report)
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    for cell in row.cells:
                        # Table-cell dimensions are not exposed as a shape, so
                        # use the parent table's approximate cell geometry.
                        class CellGeometry:
                            name = f"{shape.name} table cell"
                            width = max(1, int(shape.width / max(1, len(row.cells))))
                            height = max(1, int(shape.height / max(1, len(shape.table.rows))))
                        _fit_frame(CellGeometry(), cell.text_frame, report)

    result = report.to_dict()
    if strict and (report.out_of_bounds_shapes or report.warnings):
        raise ValueError("PowerPoint sifat tekshiruvi ogohlantirish berdi: " + " | ".join(report.warnings or []))
    logger.info(
        "PPTX quality pass: checked=%s adjusted=%s bounds=%s warnings=%s",
        report.text_shapes_checked, report.text_shapes_adjusted,
        report.out_of_bounds_shapes, len(report.warnings or []),
    )
    return result


def estimate_word_capacity(width_in: float, height_in: float, font_size_pt: float = DEFAULT_FONT_PT) -> int:
    """Conservative word budget for a text box based on its physical dimensions."""
    width_pt = max(12.0, float(width_in) * 72.0 - 24.0)
    height_pt = max(8.0, float(height_in) * 72.0 - 12.0)
    chars_per_line = max(4, int(width_pt / max(1.0, font_size_pt * CHAR_WIDTH_FACTOR)))
    line_count = max(1, int(height_pt / max(1.0, font_size_pt * LINE_HEIGHT_FACTOR)))
    estimated_words = int((chars_per_line * line_count) / 6.0)
    return max(4, min(70, estimated_words))
