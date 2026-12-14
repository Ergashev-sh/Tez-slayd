"""Native, editable PowerPoint renderer for Tez Slayd HTML/CSS semantic slides.

All text, tables, bars, cards and diagram shapes are native PowerPoint objects.
No full-slide screenshots are embedded, so users can edit slide content in PowerPoint.
"""
from __future__ import annotations

import base64
import gc
import io
import json
import logging
import re
import time
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches, Pt
from PIL import Image

from quality_engine import (
    apply_quality_pass, comparison_heading_from_content,
    is_generic_comparison_heading,
)
from universal_layout_engine import build_layout_plan
from src.templates.builtin import get_theme
from src.templates import builtin, catalog
from design_system.themes import THEMES as DESIGN_THEMES, get_theme as get_design_theme
from src.export import presenton_layout_renderer
from services.pptx_engine.icon_renderer import render_icon_badge
from services.pptx_engine.primitives import fit_text


log = logging.getLogger("tez-slayd.pptx-export")

SLIDE_W = Inches(13.333333)
SLIDE_H = Inches(7.5)

def _theme_palette(theme_id: str) -> dict[str, str]:
    """Adapt canonical theme tokens to the native renderer's stable palette keys."""
    if theme_id in DESIGN_THEMES:
        tokens = get_design_theme(theme_id)
        return {
            "bg": tokens.bg_canvas.lstrip("#"), "accent": tokens.accent_primary.lstrip("#"),
            "text": tokens.text_primary.lstrip("#"), "muted": tokens.text_secondary.lstrip("#"),
            "card": tokens.bg_card.lstrip("#"), "card_alt": tokens.bg_card_alt.lstrip("#"),
            "border": tokens.border_color.lstrip("#"), "accent_soft": tokens.accent_soft.lstrip("#"), "font_family": tokens.font_body,
            "font_heading": tokens.font_heading, "radius": tokens.border_radius,
        }
    tokens = get_theme(theme_id)
    return {
        "bg": tokens["bg_canvas"],
        "accent": tokens["accent"],
        "text": tokens["text_primary"],
        "muted": tokens["text_muted"],
        "card": tokens["bg_card"],
        "card_alt": tokens["bg_card_alt"],
        "border": tokens["border"],
        "font_family": tokens["font_family"],
        "radius": tokens["radius"],
    }


def _rgb(value: str) -> RGBColor:
    return RGBColor.from_string(value)


def _apply_theme_font(slide, palette: dict[str, str]) -> None:
    """Apply the selected template's declared font to every editable text run."""
    font_family = str(palette.get("font_family") or "Aptos")
    for shape in slide.shapes:
        if getattr(shape, "has_text_frame", False):
            for paragraph in shape.text_frame.paragraphs:
                for run in paragraph.runs:
                    run.font.name = font_family
        if getattr(shape, "has_table", False):
            for row in shape.table.rows:
                for cell in row.cells:
                    for paragraph in cell.text_frame.paragraphs:
                        for run in paragraph.runs:
                            run.font.name = font_family


def _resolve_presenton_template(theme: str) -> dict | None:
    """Load a Presenton template without making export depend on it."""
    try:
        return presenton_layout_renderer.load_template(theme)
    except Exception:
        log.warning("presenton_template_load_failed theme=%s; using native renderer", theme, exc_info=True)
        return None


def _add_text(
    slide,
    text: Any,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    size: float = 18,
    color: str = "FFFFFF",
    bold: bool = False,
    align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.MIDDLE,
    font: str = "Aptos",
):
    text_length = len(str(text if text is not None else "").strip())
    if text_length > 260:
        size = min(size, 13.5)
    elif text_length > 180:
        size = min(size, 15)
    elif text_length > 120:
        size = min(size, 16)
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    fit_text(box, str(text if text is not None else ""), font_name=font, size=size, min_size=8)
    frame = box.text_frame
    frame.vertical_anchor = valign
    paragraph = frame.paragraphs[0]
    if h < 1.0:
        paragraph.line_spacing = Pt(max(11.5, size * 1.08))
    paragraph.alignment = align
    paragraph.space_before = Pt(0)
    paragraph.space_after = Pt(0)
    run = paragraph.runs[0]
    run.font.bold = bold
    run.font.color.rgb = _rgb(color)
    return box


def _add_rect(slide, x, y, w, h, fill, *, line=None, rounded=False):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = _rgb(fill)
    if line:
        shape.line.color.rgb = _rgb(line)
        shape.line.width = Pt(1)
    else:
        shape.line.fill.background()
    return shape


def _add_oval(slide, x, y, size, fill):
    shape = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(size), Inches(size))
    shape.fill.solid()
    shape.fill.fore_color.rgb = _rgb(fill)
    shape.line.fill.background()
    return shape


def _add_bullets(slide, items, palette, *, top=2.0, font_size=16, max_items=8):
    values = [str(value).strip() for value in (items or []) if str(value).strip()][:max_items]
    if not values:
        return
    available_height = max(0.25, 6.78 - top)
    row_h = min(0.62, available_height / len(values))
    for index, value in enumerate(values):
        y = top + index * row_h
        _add_oval(slide, 0.86, y + 0.20, 0.09, palette["accent"])
        _add_text(
            slide, value, 1.12, y, 11.35, row_h,
            size=font_size, color=palette["text"],
        )


def _add_header(slide, title, number, total, palette):
    _add_text(slide, title, 0.72, 0.62, 11.9, 0.92,
              size=29, color=palette["text"], bold=True)
    _add_rect(slide, 0.76, 1.55, 1.15, 0.045, palette["accent"])


def _add_slide_number(slide, number, total, palette):
    """Place the sole brand-free page marker in the lower-right corner."""
    _add_text(slide, f"{number:02d} / {total:02d}", 11.2, 7.03, 1.35, 0.22,
              size=8, color=palette["muted"], align=PP_ALIGN.RIGHT)


def _add_picture_cover(slide, source, x: float, y: float, width: float, height: float):
    """Add an image without distortion by cropping its center to the target box."""
    if not source:
        return None
    if isinstance(source, str) and source.startswith("data:image/jpeg;base64,"):
        try:
            source = io.BytesIO(base64.b64decode(source.split(",", 1)[1], validate=True))
        except (ValueError, TypeError):
            return None
    try:
        with Image.open(source) as image:
            source_ratio = image.width / max(1, image.height)
        if hasattr(source, "seek"):
            source.seek(0)
        target_ratio = width / max(0.01, height)
        picture = slide.shapes.add_picture(source, Inches(x), Inches(y), Inches(width), Inches(height))
        if source_ratio > target_ratio:
            crop = (1 - target_ratio / source_ratio) / 2
            picture.crop_left = picture.crop_right = crop
        elif source_ratio < target_ratio:
            crop = (1 - source_ratio / target_ratio) / 2
            picture.crop_top = picture.crop_bottom = crop
        return picture
    except (OSError, ValueError, TypeError):
        log.warning("slide_image_embed_failed source=%r", source, exc_info=True)
        return None


def _render_cover(slide, item, topic, palette):
    image_path = item.get("image_path") or item.get("image_url")
    if image_path and _add_picture_cover(slide, image_path, 7.05, 1.25, 5.55, 4.95):
        _add_text(slide, item.get("title") or topic, 0.85, 2.0, 5.75, 1.9,
                  size=32, color=palette["text"], bold=True)
        _add_rect(slide, 0.9, 4.08, 1.8, 0.055, palette["accent"])
        _add_text(slide, item.get("subtitle") or topic, 0.9, 4.38, 5.65, 1.0,
                  size=17, color=palette["muted"], valign=MSO_ANCHOR.TOP)
        return
    _add_text(slide, item.get("title") or topic, 0.85, 2.25, 11.65, 1.65,
              size=38, color=palette["text"], bold=True, align=PP_ALIGN.CENTER)
    _add_rect(slide, 5.25, 4.12, 2.8, 0.055, palette["accent"])
    subtitle = item.get("subtitle") or topic
    _add_text(slide, subtitle, 1.2, 4.42, 10.9, 0.95,
              size=19, color=palette["muted"], align=PP_ALIGN.CENTER)


def _render_comparison(slide, item, palette):
    sides = item.get("comparison_sides") or []
    if len(sides) != 2:
        values = [str(value).strip() for value in (item.get("bullets") or []) if str(value).strip()]
        _add_bullets(slide, values, palette)
        return
    card_y, card_h, card_w = 2.0, 4.45, 5.75
    for index, side in enumerate(sides):
        x = 0.78 + index * 5.98
        _add_rect(slide, x, card_y, card_w, card_h, palette["card"],
                  line=palette["border"], rounded=True)
        if isinstance(side, dict):
            body = side.get("body") or side.get("text") or ""
            bullets = side.get("bullets") or []
            heading = str(side.get("title") or "").strip()
            if not heading or is_generic_comparison_heading(heading):
                heading = comparison_heading_from_content(body, bullets)
        else:
            heading, body, bullets = str(side), "", []
        if heading:
            _add_text(slide, heading, x + 0.28, card_y + 0.25, card_w - 0.56, 0.55,
                      size=20, color=palette["accent"], bold=True)
        if body:
            _add_text(slide, body, x + 0.28, card_y + 0.95, card_w - 0.56, 1.15,
                      size=15, color=palette["text"], valign=MSO_ANCHOR.TOP)
        if bullets:
            text = "\n".join(f"• {str(value)}" for value in bullets[:4])
            _add_text(slide, text, x + 0.3, card_y + 2.15, card_w - 0.6, 1.85,
                      size=14, color=palette["muted"], valign=MSO_ANCHOR.TOP)


def _render_sequence(slide, item, palette):
    steps = item.get("steps") or item.get("events") or item.get("dates") or []
    values = []
    for step in steps[:8]:
        if isinstance(step, dict):
            label = " — ".join(
                str(step.get(key)).strip()
                for key in ("date", "year", "title", "label", "body", "text")
                if step.get(key)
            )
        else:
            label = str(step)
        if label.strip():
            values.append(label.strip())
    if not values:
        _add_bullets(slide, item.get("bullets"), palette)
        return
    row_h = min(0.57, 4.55 / len(values))
    for index, label in enumerate(values):
        y = 1.95 + index * row_h
        _add_oval(slide, 0.9, y + 0.12, 0.34, palette["accent"])
        _add_text(slide, str(index + 1), 0.9, y + 0.12, 0.34, 0.34,
                  size=10, color=palette["bg"], bold=True, align=PP_ALIGN.CENTER)
        _add_rect(slide, 1.45, y + 0.06, 10.95, row_h - 0.08,
                  palette["card"], line=palette["border"], rounded=True)
        _add_text(slide, label, 1.68, y + 0.07, 10.5, row_h - 0.1,
                  size=14, color=palette["text"])


def _render_table(slide, item, palette):
    rows = item.get("rows") or []
    if not rows or not all(isinstance(row, (list, tuple)) for row in rows):
        _add_bullets(slide, item.get("bullets"), palette)
        return
    row_count = min(len(rows), 10)
    col_count = min(max((len(row) for row in rows[:row_count]), default=0), 6)
    if row_count < 2 or col_count < 2:
        _add_bullets(slide, item.get("bullets"), palette)
        return
    table_shape = slide.shapes.add_table(
        row_count, col_count, Inches(0.78), Inches(2.0), Inches(11.78), Inches(4.45)
    )
    table = table_shape.table
    for col in range(col_count):
        table.columns[col].width = Inches(11.78 / col_count)
    for row_index in range(row_count):
        table.rows[row_index].height = Inches(4.45 / row_count)
        for col_index in range(col_count):
            cell = table.cell(row_index, col_index)
            cell.text = str(rows[row_index][col_index]) if col_index < len(rows[row_index]) else ""
            cell.text_frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
            cell.fill.solid()
            cell.fill.fore_color.rgb = _rgb(
                palette["accent"] if row_index == 0 else palette["card"]
            )
            cell.margin_left = Inches(0.08)
            cell.margin_right = Inches(0.08)
            cell.margin_top = Inches(0.04)
            cell.margin_bottom = Inches(0.04)
            for paragraph in cell.text_frame.paragraphs:
                paragraph.alignment = PP_ALIGN.LEFT
                for run in paragraph.runs:
                    run.font.name = "Aptos"
                    run.font.size = Pt(12 if row_index else 13)
                    run.font.bold = row_index == 0
                    run.font.color.rgb = _rgb(palette["bg"] if row_index == 0 else palette["text"])


def _render_chart(slide, item, palette):
    values = item.get("values") or []
    parsed = []
    for value in values[:8]:
        if isinstance(value, dict):
            label, number = value.get("label", ""), value.get("value")
        else:
            label, number = str(value), value
        if isinstance(number, bool) or not isinstance(number, (int, float)):
            continue
        parsed.append((str(label), float(number)))
    if len(parsed) < 2:
        _add_bullets(slide, item.get("bullets"), palette)
        return
    max_value = max(abs(value) for _, value in parsed) or 1
    row_h = min(0.52, 4.45 / len(parsed))
    for index, (label, number) in enumerate(parsed):
        y = 2.0 + index * row_h
        _add_text(slide, label, 0.82, y, 2.0, row_h,
                  size=13, color=palette["text"], bold=True)
        bar_w = max(0.12, 7.6 * abs(number) / max_value)
        _add_rect(slide, 2.95, y + 0.11, bar_w, row_h - 0.2,
                  palette["accent"], rounded=True)
        _add_text(slide, f"{number:g}", 10.75, y, 1.5, row_h,
                  size=13, color=palette["muted"], align=PP_ALIGN.RIGHT)


def _render_image_placeholder(slide, item, palette):
    image_path = item.get("image_path") or item.get("image_url")
    picture = _add_picture_cover(slide, image_path, 3.3, 2.0, 6.75, 3.55) if image_path else None
    if not picture:
        return False
    _add_text(slide, item.get("image_alt") or "Mavzuga mos vizual izoh",
              3.55, 5.65, 6.25, 0.55, size=13, color=palette["muted"],
              align=PP_ALIGN.CENTER)
    return True


def _render_big_stats(slide, item, palette):
    values = item.get("values") or []
    valid = [value for value in values[:3] if isinstance(value, dict)
             and isinstance(value.get("value"), (int, float))
             and not isinstance(value.get("value"), bool)]
    if len(valid) != 3:
        _render_chart(slide, item, palette)
        return
    gap, card_w, card_h = 0.28, 3.78, 3.45
    for index, value in enumerate(valid):
        x, y = 0.82 + index * (card_w + gap), 2.25
        _add_rect(slide, x, y, card_w, card_h,
                  palette["card"] if index % 2 == 0 else palette["card_alt"],
                  line=palette["border"], rounded=True)
        number = f"{value['value']:g}{str(value.get('unit') or '')}"
        _add_text(slide, number, x + 0.18, y + 0.72, card_w - 0.36, 1.0,
                  size=34, color=palette["accent"], bold=True, align=PP_ALIGN.CENTER)
        _add_text(slide, str(value.get("label") or ""), x + 0.22, y + 1.9,
                  card_w - 0.44, 0.9, size=15, color=palette["text"],
                  bold=True, align=PP_ALIGN.CENTER)
    return


def _render_split_image(slide, item, palette):
    image_path = item.get("image_path") or item.get("image_url")
    picture = _add_picture_cover(slide, image_path, 0.82, 2.0, 5.35, 3.95) if image_path else None
    cards = [card for card in (item.get("cards") or [])[:3]
             if isinstance(card, dict) and card.get("heading") and card.get("body")]
    if not picture:
        return _render_cards(slide, item, palette) or _add_bullets(
            slide, item.get("bullets"), palette, top=2.05, font_size=14, max_items=4
        )
    if cards:
        for index, card in enumerate(cards):
            y = 2.0 + index * 1.38
            _add_text(slide, f"{str(card.get('icon') or '•')[:8]} {str(card['heading'])[:60]}",
                      6.55, y, 5.7, 0.38, size=15, color=palette["accent"], bold=True)
            _add_text(slide, str(card["body"])[:420], 6.55, y + 0.42, 5.7, 0.82,
                      size=12.5, color=palette["text"], valign=MSO_ANCHOR.TOP)
    else:
        _add_bullets(slide, item.get("bullets"), palette, top=2.0, font_size=14, max_items=4)
    return True


def _render_quote(slide, item, palette):
    quote = str(item.get("quote") or item.get("body") or "")
    attribution = str(item.get("attribution") or "")
    _add_rect(slide, 1.1, 2.0, 11.1, 3.75, palette["card"],
              line=palette["border"], rounded=True)
    _add_text(slide, f"“{quote}”", 1.55, 2.55, 10.2, 2.0,
              size=24, color=palette["text"], bold=True, align=PP_ALIGN.CENTER)
    if attribution:
        _add_text(slide, attribution, 1.6, 4.85, 10.1, 0.5,
                  size=14, color=palette["accent"], align=PP_ALIGN.CENTER)




def _render_agenda(slide, item, palette):
    """Two-column native agenda cards matching the browser hierarchy."""
    values = [str(value).strip() for value in (item.get("bullets") or []) if str(value).strip()][:8]
    if not values:
        return
    gap, card_w = 0.28, 5.72
    for index, value in enumerate(values):
        column, row = index % 2, index // 2
        x, y = 0.82 + column * (card_w + gap), 2.05 + row * 1.02
        _add_rect(slide, x, y, card_w, 0.82, palette["card"] if row % 2 == 0 else palette["card_alt"],
                  line=palette["border"], rounded=True)
        _add_oval(slide, x + 0.2, y + 0.22, 0.34, palette["accent"])
        _add_text(slide, str(index + 1), x + 0.2, y + 0.22, 0.34, 0.34,
                  size=10, color=palette["bg"], bold=True, align=PP_ALIGN.CENTER)
        _add_text(slide, value, x + 0.68, y + 0.12, card_w - 0.9, 0.58,
                  size=15, color=palette["text"], bold=True)


def _render_single_focus(slide, item, palette):
    """One dominant editable focus card with supporting bullets."""
    body = str(item.get("body") or item.get("key_message") or "").strip()
    bullets = item.get("bullets") or []
    _add_rect(slide, 1.0, 2.0, 11.3, 2.35, palette["card"],
              line=palette["border"], rounded=True)
    focus = body or (str(bullets[0]) if bullets else str(item.get("title") or ""))
    _add_text(slide, focus, 1.42, 2.35, 10.45, 1.55,
              size=23, color=palette["text"], bold=True, align=PP_ALIGN.CENTER)
    remaining = bullets[1:] if bullets and not body else bullets
    if remaining:
        _add_bullets(slide, remaining, palette, top=4.65, font_size=13, max_items=4)


def _render_cards(slide, item, palette):
    """Render 3–4 concise Gamma cards as editable PowerPoint shapes."""
    cards = item.get("cards") or []
    cards = [card for card in cards[:4] if isinstance(card, dict)
             and str(card.get("heading") or "").strip()
             and str(card.get("body") or "").strip()]
    if not cards:
        return False
    columns = 2 if len(cards) > 2 else len(cards)
    rows = (len(cards) + columns - 1) // columns
    gap_x, gap_y = 0.28, 0.22
    total_w, total_h = 11.72, 4.48
    card_w = (total_w - gap_x * (columns - 1)) / columns
    card_h = (total_h - gap_y * (rows - 1)) / rows
    for index, card in enumerate(cards):
        col, row = index % columns, index // columns
        x, y = 0.8 + col * (card_w + gap_x), 1.95 + row * (card_h + gap_y)
        _add_rect(slide, x, y, card_w, card_h,
                  palette["card"] if row % 2 == 0 else palette["card_alt"],
                  line=palette["border"], rounded=True)
        icon = str(card.get("icon") or "sparkles")[:32]
        heading = str(card.get("heading") or "")[:70]
        body = str(card.get("body") or "")[:420]
        metric = str(card.get("metric_or_badge") or "")[:50]
        icon_stream = render_icon_badge(icon, palette.get("accent_soft", palette["card_alt"]), palette["accent"])
        slide.shapes.add_picture(icon_stream, Inches(x + 0.22), Inches(y + 0.16), width=Inches(0.48), height=Inches(0.48))
        icon_stream.close()
        if metric:
            _add_text(slide, metric, x + 0.82, y + 0.18, card_w - 1.05, 0.34,
                      size=10, color=palette["accent"], bold=True)
        _add_text(slide, heading, x + 0.22, y + 0.78, card_w - 0.44, 0.55,
                  size=17, color=palette["text"], bold=True, valign=MSO_ANCHOR.TOP)
        _add_text(slide, body, x + 0.22, y + 1.42, card_w - 0.44, card_h - 1.62,
                  size=13, color=palette["muted"], valign=MSO_ANCHOR.TOP)
    return True


def _render_introduction(slide, item, palette):
    body = str(item.get("body") or item.get("key_message") or "").strip()
    if body:
        _add_rect(slide, 0.9, 2.0, 11.5, 1.35, palette["card"],
                  line=palette["border"], rounded=True)
        _add_text(slide, body, 1.22, 2.2, 10.85, 0.95,
                  size=18, color=palette["text"], valign=MSO_ANCHOR.TOP)
        _add_bullets(slide, item.get("bullets"), palette, top=3.65, font_size=14)
    else:
        _add_bullets(slide, item.get("bullets"), palette, top=2.05, font_size=16)

def _render_slide(slide, item, index, total, theme, topic, palette=None):
    palette = palette or _theme_palette(theme)
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = _rgb(palette["bg"])
    role = str(item.get("role") or "content")
    title = str(item.get("title") or topic)
    layout_plan = item.get("layout_plan") if isinstance(item.get("layout_plan"), dict) else {}
    archetype = str(item.get("selected_archetype") or layout_plan.get("selected_archetype")
                    or item.get("layout_type") or item.get("intent") or "")

    if role == "title" or archetype == "title":
        _render_cover(slide, item, topic, palette)
        return
    if role == "thanks" or archetype == "thanks":
        _add_text(slide, title or "E’tiboringiz uchun rahmat", 0.85, 2.75, 11.65, 1.25,
                  size=36, color=palette["text"], bold=True, align=PP_ALIGN.CENTER)
        _add_rect(slide, 5.25, 4.15, 2.8, 0.055, palette["accent"])
        return

    _add_header(slide, title, index, total, palette)
    lead = str(item.get("subtitle") or item.get("lead") or item.get("key_message") or "").strip()
    if lead:
        lead_size = 13 if len(lead) > 140 else 14
        _add_text(slide, lead, 0.82, 1.58, 11.65, 0.46,
                  size=lead_size, color=palette["muted"], valign=MSO_ANCHOR.TOP)
    intent = str(item.get("intent") or "")
    gamma_layout_type = str(item.get("gamma_layout_type") or "")
    if not archetype:
        archetype = intent
    if gamma_layout_type == "big_stats":
        _render_big_stats(slide, item, palette)
    elif gamma_layout_type == "split_image_text":
        _render_split_image(slide, item, palette)
    elif archetype in {"single_focus", "two_column"} and item.get("cards"):
        _render_cards(slide, item, palette)
    elif archetype == "agenda":
        _render_agenda(slide, item, palette)
    elif archetype == "introduction":
        _render_introduction(slide, item, palette)
    elif archetype == "single_focus":
        _render_single_focus(slide, item, palette)
    elif archetype in {"two_column", "comparison"}:
        _render_comparison(slide, item, palette)
    elif archetype in {"process", "timeline"}:
        _render_sequence(slide, item, palette)
    elif archetype == "data_table":
        _render_table(slide, item, palette)
    elif archetype == "chart":
        _render_chart(slide, item, palette)
    elif archetype == "visual_story":
        if not _render_image_placeholder(slide, item, palette):
            _render_cards(slide, item, palette) or _add_bullets(slide, item.get("bullets"), palette)
    elif archetype == "quote":
        _render_quote(slide, item, palette)
    elif archetype == "references":
        _add_bullets(slide, item.get("bullets"), palette, top=2.0, font_size=13, max_items=10)
    elif archetype == "conclusion":
        _render_cards(slide, item, palette) or _render_single_focus(slide, item, palette)
    elif role == "table" or intent == "table" or item.get("rows"):
        _render_table(slide, item, palette)
    elif role == "chart" or intent == "chart" or item.get("values"):
        _render_chart(slide, item, palette)
    elif role == "image" or intent in {"image", "visual_story"} or item.get("image_alt"):
        _render_image_placeholder(slide, item, palette)
    elif item.get("comparison_sides"):
        _render_comparison(slide, item, palette)
    elif item.get("steps") or item.get("events"):
        _render_sequence(slide, item, palette)
    elif item.get("quote"):
        _render_quote(slide, item, palette)
    else:
        body = str(item.get("body") or "")
        if body:
            _add_text(slide, body, 0.9, 2.0, 11.5, 1.1,
                      size=17, color=palette["text"], valign=MSO_ANCHOR.TOP)
            _add_bullets(slide, item.get("bullets"), palette, top=3.15, font_size=14)
        else:
            top = 2.15 if lead else 2.0
            _add_bullets(slide, item.get("bullets"), palette, top=top, font_size=15)



_PRESENTON_DEMO_COPY = re.compile(
    r"\\b(?:John\\s+Doe|JD|December\\s+2025|Product\\s+Overview|Table\\s+of\\s+Contents|Solutions)\\b",
    re.IGNORECASE,
)


def _strip_presenton_demo_copy(slide) -> None:
    """Fail closed: imported template sample strings must never reach PPTX output."""
    for shape in slide.shapes:
        if getattr(shape, "has_text_frame", False):
            current = shape.text or ""
            cleaned = _PRESENTON_DEMO_COPY.sub("", current)
            if cleaned != current:
                shape.text = re.sub(r"\\s{2,}", " ", cleaned).strip()
        if getattr(shape, "has_table", False):
            for row in shape.table.rows:
                for cell in row.cells:
                    current = cell.text or ""
                    cleaned = _PRESENTON_DEMO_COPY.sub("", current)
                    if cleaned != current:
                        cell.text = re.sub(r"\\s{2,}", " ", cleaned).strip()

def build_editable_pptx(
    slides: list[dict], theme: str, topic: str, *, return_quality_report: bool = False
) -> bytes | tuple[bytes, dict]:
    """Build a 16:9 editable PPTX; optionally return its structural quality report."""
    started_at = time.perf_counter()
    palette = _theme_palette(theme)  # Resolve and validate theme tokens once per deck.
    if not isinstance(slides, list) or not 10 <= len(slides) <= 30:
        raise ValueError("Taqdimot 10–30 slayd oralig'ida bo'lishi kerak.")

    presentation = Presentation()
    presentation.slide_width = SLIDE_W
    presentation.slide_height = SLIDE_H
    presentation.core_properties.title = str(topic)[:250]
    presentation.core_properties.subject = f"Tez Slayd • {theme}"
    first_normalized = next((item for item in slides if isinstance(item, dict)), {})
    metadata = [
        f"theme_id={theme}",
        f"schema_version={first_normalized.get('schema_version', '1.0.0')}",
    ]
    if first_normalized.get("revision") is not None:
        metadata.append(f"revision={first_normalized['revision']}")
    presentation.core_properties.keywords = ";".join(metadata)[:255]
    presentation.core_properties.author = "Tez Slayd"
    blank = presentation.slide_layouts[6]
    total = len(slides)
    presenton_template = _resolve_presenton_template(theme)
    presenton_layouts = (
        presenton_layout_renderer.prepare_layout_index(presenton_template)
        if presenton_template is not None else None
    )
    catalog_theme = theme if theme in builtin._THEMES or builtin.is_presenton_template(theme) else "minimalist-light"
    catalog_entries = builtin.build_manifest(catalog_theme)["layout_catalog"]
    archetype_by_layout_id = {
        entry["layout_id"]: entry["archetype"]
        for entry in catalog_entries
        if isinstance(entry, dict) and entry.get("layout_id") and entry.get("archetype")
    }
    previous_presenton_layout_id = None
    used_presenton_layout_ids: set[str] = set()
    for index, item in enumerate(slides, start=1):
        normalized = dict(item) if isinstance(item, dict) else {}
        normalized_theme = normalized.get("theme_id")
        if normalized_theme and normalized_theme != theme:
            raise ValueError(f"{index}-slayd theme_id qiymati export theme bilan mos emas.")
        layout_id = normalized.get("layout_id")
        archetype = normalized.get("selected_archetype") or normalized.get("layout_type")
        catalog_archetype = archetype_by_layout_id.get(layout_id) if layout_id else None
        if layout_id and catalog_archetype is None:
            raise ValueError(f"{index}-slayd layout_id katalogda topilmadi.")
        if layout_id and archetype and catalog_archetype != archetype:
            raise ValueError(f"{index}-slayd layout_id selected_archetype bilan mos emas.")
        if layout_id and not archetype:
            normalized["selected_archetype"] = catalog_archetype
        slide = presentation.slides.add_slide(blank)
        if presenton_template is not None:
            try:
                previous_presenton_layout_id = presenton_layout_renderer.render_slide(
                    slide, normalized, index, total, theme, presenton_template, topic,
                    presenton_layouts, used_presenton_layout_ids,
                    previous_presenton_layout_id,
                )
            except Exception:
                log.warning(
                    "presenton_slide_render_failed theme=%s slide=%s; falling back to native renderer",
                    theme, index, exc_info=True,
                )
                # Discard any partial Presenton shapes before drawing the clean fallback.
                for partial_shape in list(slide.shapes):
                    element = partial_shape._element
                    element.getparent().remove(element)
                _render_slide(slide, normalized, index, total, theme, topic, palette)
        else:
            _render_slide(slide, normalized, index, total, theme, topic, palette)
        _strip_presenton_demo_copy(slide)
        _add_slide_number(slide, index, total, palette)
        _apply_theme_font(slide, palette)
    if presenton_template is not None:
        try:
            presenton_layout_renderer.clear_cache()
        except Exception:
            log.warning("presenton_template_cache_clear_failed theme=%s", theme, exc_info=True)

    # Reuse the canonical lightweight quality engine before serializing.
    # It adjusts text fitting and reports out-of-bounds elements without a browser.
    quality_report = apply_quality_pass(presentation, strict=False)
    buffer = io.BytesIO()
    presentation.save(buffer)
    result = buffer.getvalue()
    with zipfile.ZipFile(io.BytesIO(result)) as archive:
        slide_xml_count = 0
        picture_tag = "{http://schemas.openxmlformats.org/presentationml/2006/main}pic"
        xfrm_tag = "{http://schemas.openxmlformats.org/drawingml/2006/main}xfrm"
        ext_tag = "{http://schemas.openxmlformats.org/drawingml/2006/main}ext"
        for member in archive.infolist():
            # Reading each member once validates its CRC; slide XML is parsed
            # from those same bytes rather than reopening it later.
            with archive.open(member, "r") as source:
                payload = source.read()
            name = member.filename
            if not (name.startswith("ppt/slides/slide") and name.endswith(".xml")):
                continue
            slide_xml_count += 1
            root = ET.fromstring(payload)
            for picture in root.iter(picture_tag):
                properties = picture.find(
                    "{http://schemas.openxmlformats.org/presentationml/2006/main}spPr"
                )
                transform = properties.find(xfrm_tag) if properties is not None else None
                extent = transform.find(ext_tag) if transform is not None else None
                if extent is None:
                    continue
                width = int(extent.get("cx", "0"))
                height = int(extent.get("cy", "0"))
                if width >= int(SLIDE_W * 0.98) and height >= int(SLIDE_H * 0.98):
                    raise RuntimeError("Editable PPTX ichida full-slide rasm topildi.")
        if slide_xml_count != total:
            raise RuntimeError("PPTX slaydlar soni tekshiruvdan o'tmadi.")
    duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
    log.info(
        "pptx_export_complete %s",
        json.dumps({
            "event": "pptx_export_complete",
            "slide_count": total,
            "theme_id": theme,
            "duration_ms": duration_ms,
            "output_bytes": len(result),
            "format": "pptx",
            "layout": "16:9",
        }, sort_keys=True, separators=(",", ":")),
    )
    del presentation
    if presenton_template is not None:
        del presenton_layouts, presenton_template
    gc.collect()
    return (result, quality_report) if return_quality_report else result


@dataclass(frozen=True)
class NativeExportedDeck:
    """Small in-memory result returned by the production native exporter."""

    pptx: bytes
    slide_count: int
    theme: str
    quality_report: dict | None = None


def outline_to_native_slides(outline: Any, theme: str | None = None) -> list[dict]:
    """Normalize the outline and resolve the same versioned layout catalog as HTML."""

    source = list(getattr(outline, "slides", []) or [])
    count = int(getattr(outline, "slide_count", 0) or len(source))
    if not 10 <= count <= 30 or len(source) != count:
        raise ValueError("Taqdimot 10–30 slayd oralig‘ida va to‘liq bo‘lishi kerak.")
    topic = str(getattr(outline, "topic", "Tez Slayd")).strip() or "Tez Slayd"
    result: list[dict] = []
    for index, item in enumerate(source):
        title = str(getattr(item, "title", "") or "").strip()
        bullets = getattr(item, "bullets", [])
        if not isinstance(bullets, list):
            bullets = []
        clean_bullets = [str(value).strip() for value in bullets if str(value).strip()][:8]
        visual_type = str(getattr(item, "visual_type", "content") or "content")
        rows = getattr(item, "rows", [])
        sides = getattr(item, "comparison_sides", [])
        steps = getattr(item, "steps", [])
        values = getattr(item, "values", [])
        gamma_layout_type = str(getattr(item, "layout_type", "") or "")
        if gamma_layout_type == "key_takeaway_quote" and not str(getattr(item, "quote", "") or "").strip():
            visual_fields_quote = clean_bullets[0] if clean_bullets else str(getattr(item, "subtitle", "") or title)
        else:
            visual_fields_quote = str(getattr(item, "quote", "") or "")
        visual_fields = {
            "intent": visual_type,
            "rows": rows if isinstance(rows, list) else [],
            "comparison_sides": sides if isinstance(sides, list) else [],
            "steps": steps if isinstance(steps, list) else [],
            "values": values if isinstance(values, list) else [],
            "quote": visual_fields_quote,
            "attribution": str(getattr(item, "attribution", "") or ""),
            "image_alt": str(getattr(item, "image_alt", "") or ""),
            "image_query": str(getattr(item, "image_query", "") or ""),
            "image_url": str(getattr(item, "image_url", "") or ""),
            "image_path": str(getattr(item, "image_path", "") or ""),
            "cards": list(getattr(item, "cards", []) or []),
            "gamma_layout_type": gamma_layout_type,
        }
        # Preserve newer normalized fields when present; older SlideContent
        # objects simply omit them and remain fully compatible.
        for field in ("layout_type", "selected_archetype", "layout_id", "layout_intent", "key_message", "body", "body_blocks"):
            value = getattr(item, field, None)
            if value is not None:
                visual_fields[field] = value
        if index == 0:
            result.append({
                "role": "title", "title": title or topic,
                "subtitle": str(getattr(item, "subtitle", "") or topic),
                "bullets": [],
                **visual_fields,
            })
        elif index == count - 1:
            result.append({
                "role": "thanks", "title": title or "E’tiboringiz uchun rahmat",
                "bullets": [],
            })
        elif index == count - 3:
            result.append({
                "role": "conclusion", "title": title or "Xulosa",
                "bullets": clean_bullets,
                **visual_fields,
            })
        elif index == count - 2:
            result.append({
                "role": "references", "title": title or "Foydalanilgan manbalar",
                "bullets": clean_bullets,
            })
        elif index == 1:
            result.append({
                "role": "agenda", "title": title or "Reja",
                "bullets": clean_bullets,
            })
        elif index == 2:
            result.append({
                "role": "introduction", "title": title or "Kirish",
                "bullets": clean_bullets,
                **visual_fields,
            })
        else:
            if not title or not clean_bullets:
                raise ValueError(f"{index + 1}-slaydda sarlavha yoki mazmun yetishmayapti.")
            role = visual_type if visual_type in {"table", "chart", "image"} else "content"
            result.append({
                "role": role, "title": title, "bullets": clean_bullets,
                **visual_fields,
            })
    # Map Gamma's public layout vocabulary to the shared 16-template archetype catalog.
    gamma_layout_map = {
        "hero_title": "title",
        "split_image_text": "visual_story",
        "bento_grid": "two_column",
        "big_stats": "chart",
        "comparison_columns": "comparison",
        "timeline_steps": "timeline",
        "key_takeaway_quote": "quote",
    }
    for item in result:
        if item.get("role") in {"title", "thanks"}:
            continue
        if item.get("role") == "conclusion":
            item["selected_archetype"] = "conclusion"
            continue
        gamma_layout = str(item.get("layout_type") or "").strip()
        requested = gamma_layout_map.get(gamma_layout)
        has_image = bool(item.get("image_path") or item.get("image_url"))
        if has_image:
            requested = "visual_story"
        elif requested == "visual_story":
            requested = "two_column"
        elif requested == "quote" and not item.get("quote"):
            requested = "two_column"
        if requested:
            item["selected_archetype"] = requested

    # Use the same semantic planner AND manifest resolver as the HTML preview.
    layout_theme = theme or str(getattr(outline, "theme_id", "academic-blue") or "academic-blue")
    tokens = get_design_theme(layout_theme).as_dict() if layout_theme in DESIGN_THEMES else get_theme(layout_theme)
    catalog_theme = layout_theme if layout_theme in builtin._THEMES or builtin.is_presenton_template(layout_theme) else "minimalist-light"
    plan = build_layout_plan(result, {"renderer": "builtin_html"})
    raw_plans = plan["plans"]
    supported = {
        "title", "agenda", "introduction", "single_focus", "two_column",
        "comparison", "process", "timeline", "data_table", "chart",
        "visual_story", "quote", "conclusion", "references", "thanks",
    }
    for item, slide_plan in zip(result, raw_plans):
        requested = item.get("selected_archetype") or item.get("layout_type")
        if isinstance(requested, str) and requested in supported:
            slide_plan["selected_archetype"] = requested
    resolved_layouts = catalog.resolve_layout_compatibility(
        {"layout_catalog": builtin.build_manifest(catalog_theme)["layout_catalog"]},
        raw_plans,
    )
    schema_version = getattr(outline, "schema_version", tokens.get("schema_version", "1.0.0"))
    revision = getattr(outline, "revision", None)
    for item, slide_plan, resolved in zip(result, raw_plans, resolved_layouts):
        slide_plan["layout_id"] = resolved["layout_id"]
        slide_plan["regions"] = resolved["regions"]
        slide_plan["capacity"] = resolved["capacity"]
        slide_plan["layout_overflow"] = resolved["overflow"]
        item["layout_type"] = slide_plan["selected_archetype"]
        item["selected_archetype"] = slide_plan["selected_archetype"]
        item["layout_id"] = resolved["layout_id"]
        item["layout_plan"] = slide_plan
        item["theme_id"] = layout_theme
        item["schema_version"] = str(schema_version)
        if revision is not None:
            item["revision"] = str(revision)
    return result


async def export_outline(outline: Any, theme: str) -> NativeExportedDeck:
    """Production export path: normalize and build editable PPTX without HTML/browser work."""
    _theme_palette(theme)  # Fail closed for unknown theme IDs.
    slides = outline_to_native_slides(outline, theme=theme)
    topic = str(getattr(outline, "topic", "Tez Slayd")).strip() or "Tez Slayd"
    pptx, quality_report = build_editable_pptx(
        slides, theme, topic, return_quality_report=True
    )
    return NativeExportedDeck(
        pptx=pptx, slide_count=len(slides), theme=theme,
        quality_report=quality_report,
    )
