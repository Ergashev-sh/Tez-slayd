"""PowerPoint text-fit and slide-boundary quality checks.

This module intentionally uses only python-pptx and the Python standard library so
it remains lightweight on Alwaysdata. It does not render slides; it estimates text
fit from shape geometry and asks PowerPoint to fit text to its existing box.
"""
from __future__ import annotations

import logging
import math
from io import BytesIO
from dataclasses import asdict, dataclass
from typing import Iterable

from pptx import Presentation
from pptx.enum.text import MSO_AUTO_SIZE

logger = logging.getLogger("tez-slayd.quality")

EMU_PER_INCH = 914400
EMU_PER_POINT = 12700
DEFAULT_FONT_PT = 18.0
MIN_FONT_PT = 8.5
CHAR_WIDTH_FACTOR = 0.53
LINE_HEIGHT_FACTOR = 1.2


@dataclass
class QualityReport:
    text_shapes_checked: int = 0
    text_shapes_adjusted: int = 0
    text_shapes_at_minimum: int = 0
    out_of_bounds_shapes: int = 0
    warnings: list[str] | None = None

    def to_dict(self) -> dict:
        result = asdict(self)
        result["warnings"] = result["warnings"] or []
        return result


def _shape_children(shape):
    if getattr(shape, "shape_type", None) == 6:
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
    text = _frame_text(frame)
    if not text or shape.width <= 0 or shape.height <= 0:
        return

    report.text_shapes_checked += 1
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

    # PowerPoint's native fit mode is a final safeguard for font/theme differences.
    try:
        frame.word_wrap = True
        frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    except (AttributeError, ValueError):
        pass

    final_size = min(original_size, _font_size_pt(frame))
    final_required = _estimate_required_height_pt(frame, final_size, shape.width)
    if final_required > height_pt:
        report.warnings = report.warnings or []
        report.warnings.append(
            f"{shape.name}: matn taxminiy sig‘imdan katta ({final_required:.0f}pt / {height_pt:.0f}pt)."
        )


def _check_bounds(shape, slide_width: int, slide_height: int, report: QualityReport, slide_no: int) -> None:
    if shape.width <= 0 or shape.height <= 0:
        return
    if (
        shape.left < 0 or shape.top < 0
        or shape.left + shape.width > slide_width
        or shape.top + shape.height > slide_height
    ):
        report.out_of_bounds_shapes += 1
        report.warnings = report.warnings or []
        report.warnings.append(f"{slide_no}-slayd, {shape.name}: obyekt slayd chegarasidan chiqib ketgan.")



def analyze_design_consistency(presentation) -> dict:
    """Audit typography and explicit text colors without changing template styling."""
    font_sizes = []
    font_families = set()
    text_colors = set()
    title_sizes = []
    body_sizes = []

    for slide in presentation.slides:
        for shape in _iter_shapes(slide.shapes):
            if not getattr(shape, "has_text_frame", False):
                continue
            text = _frame_text(shape.text_frame)
            if not text:
                continue
            is_title_region = (
                shape.top <= presentation.slide_height * 0.25
                and shape.height <= presentation.slide_height * 0.2
                and len(text.split()) <= 14
            )
            for paragraph in shape.text_frame.paragraphs:
                for run in paragraph.runs:
                    if not run.text.strip():
                        continue
                    if run.font.size is not None:
                        size = round(run.font.size.pt, 1)
                        font_sizes.append(size)
                        (title_sizes if is_title_region else body_sizes).append(size)
                    if run.font.name:
                        font_families.add(run.font.name)
                    try:
                        if run.font.color.type is not None and run.font.color.rgb is not None:
                            text_colors.add(str(run.font.color.rgb).upper())
                    except (AttributeError, TypeError, ValueError):
                        # Theme/scheme colors are intentionally not resolved or rewritten.
                        pass

    unique_sizes = sorted(set(font_sizes))
    unique_colors = sorted(text_colors)
    warnings = []
    if len(unique_sizes) > 5:
        warnings.append("Shrift o‘lchamlari haddan tashqari ko‘p; 2–5 pog‘onali tipografik ierarxiya tavsiya etiladi.")
    if len(font_families) > 2:
        warnings.append("Bir nechta shrift oilasi ishlatilgan; 1–2 ta shrift bilan cheklash tavsiya etiladi.")
    if len(unique_colors) > 6:
        warnings.append("Matn ranglari ko‘p; asosiy va urg‘u ranglarini izchil ishlating.")

    title_average = round(sum(title_sizes) / len(title_sizes), 1) if title_sizes else None
    body_average = round(sum(body_sizes) / len(body_sizes), 1) if body_sizes else None
    hierarchy_ok = (
        title_average is None or body_average is None or title_average >= body_average
    )
    if not hierarchy_ok:
        warnings.append("Sarlavha hududlaridagi o‘rtacha shrift asosiy matndan kichik.")

    return {
        "font_size_levels": unique_sizes,
        "font_families": sorted(font_families),
        "explicit_text_colors": unique_colors,
        "title_font_average_pt": title_average,
        "body_font_average_pt": body_average,
        "typographic_hierarchy_ok": hierarchy_ok,
        "warnings": warnings,
        "note": "Tahlil faqat aniq belgilangan shrift va ranglarni hisoblaydi; mavzu ranglari o‘zgartirilmaydi.",
    }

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
        # Group-child coordinates are relative to their parent group, so only
        # top-level shapes are checked against full-slide boundaries.
        for shape in slide.shapes:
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
    result["design_consistency"] = analyze_design_consistency(presentation)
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


def _intersection_ratio(first, second) -> float:
    """Return intersection area divided by the smaller shape area."""
    left = max(first.left, second.left)
    top = max(first.top, second.top)
    right = min(first.left + first.width, second.left + second.width)
    bottom = min(first.top + first.height, second.top + second.height)
    if right <= left or bottom <= top:
        return 0.0
    smaller_area = min(first.width * first.height, second.width * second.height)
    return (right - left) * (bottom - top) / max(1, smaller_area)


def analyze_presentation_quality(presentation, layout_plan: dict | None = None) -> dict:
    """Run a non-destructive, deterministic QA audit over the finished deck.

    The audit deliberately reports possible issues instead of moving or deleting
    template objects. Intentional decorative overlaps and theme styling remain
    untouched; only near-total text-box collisions are raised as warnings.
    """
    issues: list[dict] = []
    slide_reports: list[dict] = []
    total_words = 0
    total_images = 0

    def add_issue(code: str, severity: str, slide_no: int | None, message: str) -> None:
        issues.append({
            "code": code,
            "severity": severity,
            "slide": slide_no,
            "message": message,
        })

    for slide_no, slide in enumerate(presentation.slides, start=1):
        text_shapes = []
        words_on_slide = 0
        image_count = 0
        table_count = 0
        chart_count = 0
        min_font = None
        max_font = None
        visible_content = False

        for shape in slide.shapes:
            if (
                shape.width > 0 and shape.height > 0
                and (
                    shape.left < 0 or shape.top < 0
                    or shape.left + shape.width > presentation.slide_width
                    or shape.top + shape.height > presentation.slide_height
                )
            ):
                add_issue(
                    "out_of_bounds", "warning", slide_no,
                    f"{shape.name}: obyekt slayd chegarasidan tashqariga chiqqan.",
                )
            if getattr(shape, "has_text_frame", False):
                text = _frame_text(shape.text_frame)
                if text:
                    visible_content = True
                    text_shapes.append(shape)
                    words = len(text.split())
                    words_on_slide += words
                    sizes = [
                        run.font.size.pt
                        for paragraph in shape.text_frame.paragraphs
                        for run in paragraph.runs
                        if run.font.size is not None
                    ]
                    if sizes:
                        current_min, current_max = min(sizes), max(sizes)
                        min_font = current_min if min_font is None else min(min_font, current_min)
                        max_font = current_max if max_font is None else max(max_font, current_max)
                        if current_min < MIN_FONT_PT:
                            add_issue(
                                "tiny_text", "warning", slide_no,
                                f"{shape.name}: shrift {current_min:.1f} pt — o‘qilishi qiyin bo‘lishi mumkin.",
                            )
                    capacity = estimate_word_capacity(
                        shape.width / EMU_PER_INCH,
                        shape.height / EMU_PER_INCH,
                        max(sizes, default=DEFAULT_FONT_PT),
                    )
                    if words > max(12, capacity * 1.4):
                        add_issue(
                            "text_density", "warning", slide_no,
                            f"{shape.name}: {words} ta so‘z taxminiy sig‘imdan ({capacity}) ko‘p.",
                        )

            if getattr(shape, "has_table", False):
                table_count += 1
                visible_content = True
            if getattr(shape, "has_chart", False):
                chart_count += 1
                visible_content = True
            if getattr(shape, "shape_type", None) == 13:
                image_count += 1
                visible_content = True

        for index, first in enumerate(text_shapes):
            for second in text_shapes[index + 1:]:
                if _intersection_ratio(first, second) >= 0.82:
                    add_issue(
                        "text_overlap", "warning", slide_no,
                        f"{first.name} va {second.name}: matn bloklari deyarli bir joyni egallagan.",
                    )

        if not visible_content:
            add_issue(
                "empty_slide", "warning", slide_no,
                "Slaydda ko‘rinadigan matn, rasm, jadval yoki diagramma topilmadi.",
            )
        if words_on_slide > 110:
            add_issue(
                "dense_slide", "warning", slide_no,
                f"Slaydda {words_on_slide} ta so‘z bor; mazmunni bir necha slaydga ajratish tavsiya etiladi.",
            )

        total_words += words_on_slide
        total_images += image_count
        slide_reports.append({
            "slide": slide_no,
            "word_count": words_on_slide,
            "text_blocks": len(text_shapes),
            "images": image_count,
            "tables": table_count,
            "charts": chart_count,
            "min_font_pt": round(min_font, 1) if min_font is not None else None,
            "max_font_pt": round(max_font, 1) if max_font is not None else None,
            "has_visible_content": visible_content,
        })

    if isinstance(layout_plan, dict):
        plans = layout_plan.get("plans")
        if not isinstance(plans, list) or len(plans) != len(presentation.slides):
            add_issue(
                "layout_plan_mismatch", "critical", None,
                "Universal Layout Engine rejasi yakuniy slaydlar soniga mos emas.",
            )
        else:
            expected = list(range(1, len(presentation.slides) + 1))
            actual = [
                item.get("output_slide") if isinstance(item, dict) else None
                for item in plans
            ]
            if actual != expected:
                add_issue(
                    "layout_plan_order", "critical", None,
                    "Layout plan slayd raqamlari ketma-ketligi noto‘g‘ri.",
                )

    warnings = [item["message"] for item in issues]
    weights = {"critical": 25, "warning": 7, "info": 1}
    score = max(0, 100 - sum(weights.get(item["severity"], 0) for item in issues))
    critical_count = sum(item["severity"] == "critical" for item in issues)
    warning_count = sum(item["severity"] == "warning" for item in issues)
    grade = "A" if score >= 95 else "B" if score >= 85 else "C" if score >= 70 else "D"

    return {
        "quality_score": score,
        "grade": grade,
        "ready_for_delivery": critical_count == 0,
        "review_required": critical_count > 0 or score < 85,
        "slide_count": len(presentation.slides),
        "total_words": total_words,
        "total_images": total_images,
        "issues": issues,
        "critical_issues": critical_count,
        "warnings_count": warning_count,
        "slides": slide_reports,
        "warnings": warnings,
    }


def finalize_pptx_quality(
    pptx_bytes: bytes,
    *,
    expected_slide_count: int,
    layout_plan: dict | None = None,
) -> tuple[bytes, dict]:
    """Apply safe text fitting, audit the final deck, and validate its PPTX package.

    This is intended to run after Visual Engine insertion, immediately before
    the file is archived or delivered to Telegram.
    """
    if not isinstance(pptx_bytes, (bytes, bytearray)) or not pptx_bytes:
        raise ValueError("PowerPoint fayli bo‘sh yoki noto‘g‘ri formatda.")

    presentation = Presentation(BytesIO(pptx_bytes))
    if len(presentation.slides) != expected_slide_count:
        raise ValueError(
            f"Slaydlar soni mos emas: {len(presentation.slides)} ta, kutilgani {expected_slide_count} ta."
        )

    repair_report = apply_quality_pass(presentation)
    audit_report = analyze_presentation_quality(presentation, layout_plan=layout_plan)
    if audit_report["critical_issues"]:
        details = " | ".join(
            item["message"] for item in audit_report["issues"]
            if item["severity"] == "critical"
        )
        raise ValueError("PowerPoint sifat nazorati kritik xato topdi: " + details)
    output = BytesIO()
    presentation.save(output)
    finalized = output.getvalue()

    from pptx_validator import validate_pptx_bytes
    structural_report = validate_pptx_bytes(
        finalized, expected_slide_count=expected_slide_count
    )
    report = {
        "repair": repair_report,
        "audit": audit_report,
        "structure": structural_report,
        "ready_for_delivery": bool(structural_report.get("valid")) and audit_report["ready_for_delivery"],
    }
    return finalized, report
