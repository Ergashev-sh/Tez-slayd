"""Presenton ``template.json`` -> ``python-pptx`` 1:1 layout renderer.

A Presenton theme is authored once as a JSON design file --
``src/templates/presenton/<theme_id>/template.json`` -- against a fixed
1280x720 design canvas. This module reads that file and draws its
``layouts[]`` as native, editable PowerPoint shapes on a 16:9 widescreen
slide (``13.333 x 7.5`` inches, matching
:data:`src.export.pptx_native.SLIDE_W` / ``SLIDE_H``), proportionally scaling
every coordinate from the design canvas into EMU.

It intentionally knows nothing about :mod:`src.export.pptx_native`'s own
archetype renderers; the two are meant to sit side by side behind the same
per-slide call so a deck can mix themes that do and do not have a Presenton
template without the caller needing to care which one drew a given slide
(see ``pptx_native.build_editable_pptx``, which is the only caller).

Failure posture
----------------
Nothing here mutates a slide until a layout has actually been selected for
it. ``select_layout`` -- the first thing :func:`render_slide` does -- is
the only step that can fail before any shape is added, so a caller that
wants a clean fall back to the standard renderer for a slide only needs to
catch whatever :func:`render_slide` raises; no partially-drawn shapes will
be left behind. Failures *within* an already-selected layout (one
malformed component, a missing image file, ...) are caught and logged
per-component instead, so one bad element degrades that one piece of the
slide rather than the whole render.
"""
from __future__ import annotations

import base64
import io
import json
import logging
from pathlib import Path

from PIL import Image
from typing import Any

from pptx.enum.text import MSO_AUTO_SIZE, PP_ALIGN
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

log = logging.getLogger("tez-slayd.pptx-export.presenton")

REPO_ROOT = Path(__file__).resolve().parents[2]

# Overridable (tests point this at a fixture directory instead of monkeypatching
# every call site) rather than a hardcoded constant used directly everywhere.
TEMPLATES_ROOT = REPO_ROOT / "src" / "templates" / "presenton"

# Presenton authors every template against this fixed design canvas.
CANVAS_W = 1280
CANVAS_H = 720

# Computed the same way as src.export.pptx_native.SLIDE_W / SLIDE_H (16:9
# widescreen: 13.333333in x 7.5in) so the two stay bit-identical without a
# circular import between the two modules.
SLIDE_W_EMU = int(Inches(13.333333))
SLIDE_H_EMU = int(Inches(7.5))

_TEXT_ROLES = ("title", "subtitle", "body", "bullets")
_DEFAULT_FONT_PT = {"title": 34.0, "subtitle": 18.0, "body": 16.0, "bullets": 15.0}


class LayoutNotFoundError(LookupError):
    """Raised when a template has no ``layouts[]`` entry to render with."""


# ---------------------------------------------------------------------------
# Template loading / cache
# ---------------------------------------------------------------------------
# Only one theme's template.json is ever kept in memory, and only for as long
# as the deck being built needs it -- the AlwaysData host this runs on has a
# 60MB process RAM budget, and a single deck only ever uses one theme.
_cache: dict[str, Any] = {"theme_id": None, "template": None}


def _template_path(theme_id: str) -> Path:
    return TEMPLATES_ROOT / theme_id / "template.json"


def load_template(theme_id: str) -> dict | None:
    """Return the parsed ``template.json`` for ``theme_id``, or ``None``.

    ``None`` means "no Presenton template for this theme" -- the normal,
    expected case for every built-in Tez Slayd theme and for any theme
    whose import (PR #93) has not landed yet. Callers that want a
    fail-closed-to-fallback policy for a *malformed* template (bad JSON, or
    JSON missing the ``layouts`` list this renderer requires) should catch
    the exceptions this can raise around the call, rather than this module
    silently treating a broken template the same as a missing one.
    """
    if _cache["theme_id"] == theme_id and _cache["template"] is not None:
        return _cache["template"]
    path = _template_path(theme_id)
    if not path.is_file():
        return None
    with path.open("r", encoding="utf-8") as handle:
        template = json.load(handle)
    if not isinstance(template, dict) or not isinstance(template.get("layouts"), list):
        raise ValueError(f"'{theme_id}' uchun template.json yaroqsiz: 'layouts' topilmadi.")
    _cache["theme_id"] = theme_id
    _cache["template"] = template
    return template


def clear_cache() -> None:
    """Drop the cached template (if any) and free it immediately.

    Called once a deck that used a Presenton template is fully built, so
    the parsed JSON doesn't linger in memory between exports. Collection is
    deliberately left to the deck-level exporter, which collects only once.
    """
    _cache["theme_id"] = None
    _cache["template"] = None


# ---------------------------------------------------------------------------
# Coordinate conversion: Presenton's 1280x720 design canvas -> EMU.
# ---------------------------------------------------------------------------

def _emu_x(px: float) -> int:
    return int(round(px / CANVAS_W * SLIDE_W_EMU))


def _emu_y(px: float) -> int:
    return int(round(px / CANVAS_H * SLIDE_H_EMU))


def _emu_w(px: float) -> int:
    return max(1, int(round(px / CANVAS_W * SLIDE_W_EMU)))


def _emu_h(px: float) -> int:
    return max(1, int(round(px / CANVAS_H * SLIDE_H_EMU)))


def _get_box(component: dict) -> tuple[float, float, float, float]:
    """Return ``(x, y, w, h)`` in design-canvas pixels, clamped to the canvas."""
    position = component.get("position") if isinstance(component.get("position"), dict) else {}
    size = component.get("size") if isinstance(component.get("size"), dict) else {}
    x = float(position.get("x", 0) or 0)
    y = float(position.get("y", 0) or 0)
    x = max(0.0, min(x, CANVAS_W))
    y = max(0.0, min(y, CANVAS_H))
    width_raw = size.get("width", component.get("width"))
    height_raw = size.get("height", component.get("height"))
    w = float(width_raw) if isinstance(width_raw, (int, float)) and width_raw else (CANVAS_W - x)
    h = float(height_raw) if isinstance(height_raw, (int, float)) and height_raw else (CANVAS_H - y)
    w = max(1.0, min(w, CANVAS_W - x))
    h = max(1.0, min(h, CANVAS_H - y))
    return x, y, w, h


def _rgb(value: Any, fallback: str = "000000") -> RGBColor:
    text = str(value if value else fallback).lstrip("#") or fallback
    try:
        return RGBColor.from_string(text.upper())
    except (ValueError, TypeError):
        return RGBColor.from_string(fallback)


def _set_fill_alpha(shape, opacity: float) -> None:
    """Best-effort alpha-channel transparency on a shape's solid fill.

    Uses python-pptx's underlying oxml tree directly (there is no public
    opacity API). Any failure is swallowed: an opaque fill is always a safe
    fallback, never worth aborting a slide render over.
    """
    try:
        color_elm = shape.fill.fore_color._xFill.eg_colorChoice  # noqa: SLF001
        if color_elm is None:
            return
        for existing in color_elm.findall(qn("a:alpha")):
            color_elm.remove(existing)
        alpha_elm = color_elm.makeelement(qn("a:alpha"), {})
        alpha_elm.set("val", str(int(round(max(0.0, min(1.0, float(opacity))) * 100000))))
        color_elm.append(alpha_elm)
    except Exception:  # pragma: no cover - defensive, never fatal
        log.debug("presenton_fill_alpha_skipped", exc_info=True)


# ---------------------------------------------------------------------------
# Archetype -> layout selection
# ---------------------------------------------------------------------------
# Keyword groups searched (in priority order) against a layout's `id` +
# `description`. Tez Slayd's own fifteen archetype names (see
# src.templates.builtin._LAYOUT_CATALOG) map onto Presenton's own layout
# naming conventions, which are closer to the shapes a generic slide deck
# tool exposes (title_slide, table_of_contents, bullet_points, comparison,
# chart/table/metrics, timeline/process, a closing slide, ...).
_ARCHETYPE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "title": ("title_slide", "title", "cover", "intro"),
    "agenda": ("table_of_contents", "toc", "agenda", "contents", "index"),
    "introduction": ("bullet_points", "intro", "overview", "bullets"),
    "single_focus": ("bullet_points", "focus", "statement", "bullets"),
    "two_column": ("comparison", "two_column", "compare", "versus"),
    "comparison": ("comparison", "compare", "versus", "two_column"),
    "process": ("process", "timeline", "steps", "sequence"),
    "timeline": ("timeline", "process", "steps", "sequence"),
    "data_table": ("table", "data_table", "metrics"),
    "chart": ("chart", "graph", "metrics", "data"),
    "visual_story": ("visual_story", "image", "photo", "story"),
    "quote": ("quote", "testimonial"),
    "conclusion": ("conclusion", "summary", "closing", "ending"),
    "references": ("references", "sources", "bibliography", "bullet_points"),
    "thanks": ("thanks", "closing", "ending", "final"),
}
_DEFAULT_KEYWORDS: tuple[str, ...] = ("bullet_points", "content", "body")


def _layout_text(layout: dict) -> str:
    return f"{layout.get('id', '')} {layout.get('description', '')}".casefold()


def select_layout(template: dict, archetype: str, exclude_ids: set[str] | None = None) -> dict:
    """Pick the best semantic layout, excluding layouts already used in this deck."""
    layouts = [item for item in template.get("layouts", []) if isinstance(item, dict)]
    if not layouts:
        raise LayoutNotFoundError("Shablonda birorta ham 'layouts' yozuvi yo'q.")
    excluded = exclude_ids or set()
    available = [item for item in layouts if str(item.get("id") or "") not in excluded]
    # Prefer an unused layout. If every layout was consumed, let the caller
    # reset its deck-local rotation and retry while still avoiding adjacency.
    candidates = available or layouts
    keywords = _ARCHETYPE_KEYWORDS.get(archetype, _DEFAULT_KEYWORDS)
    ranked = []
    for position, layout in enumerate(candidates):
        text = _layout_text(layout)
        rank = next((rank for rank, keyword in enumerate(keywords) if keyword in text), None)
        if rank is not None:
            ranked.append((rank, position, layout))
    if ranked:
        return min(ranked, key=lambda value: (value[0], value[1]))[2]
    for layout in candidates:
        if any(keyword in _layout_text(layout) for keyword in _DEFAULT_KEYWORDS):
            return layout
    return candidates[0]

def prepare_layout_index(template: dict) -> dict[str, tuple[dict, tuple[dict, ...]]]:
    """Resolve every supported archetype and its component tree once per deck."""
    prepared: dict[str, tuple[dict, tuple[dict, ...]]] = {}
    for archetype in (*_ARCHETYPE_KEYWORDS.keys(), "__default__"):
        layout = select_layout(template, archetype if archetype != "__default__" else "")
        prepared[archetype] = (layout, tuple(_component_items(layout)))
    return prepared


def _component_items(layout: dict) -> list[dict]:
    """Components (background/structure) drawn first, elements on top."""
    items: list[dict] = []
    for key in ("components", "elements"):
        value = layout.get(key)
        if isinstance(value, list):
            items.extend(entry for entry in value if isinstance(entry, dict))
    return items


# ---------------------------------------------------------------------------
# Drawing: vectors
# ---------------------------------------------------------------------------

def _render_vector(slide, component: dict, colors: dict) -> None:
    if component.get("shape") != "polygon":
        log.debug("presenton_vector_shape_skipped shape=%r", component.get("shape"))
        return
    raw_points = component.get("points")
    if not isinstance(raw_points, list) or len(raw_points) < 3:
        return
    position = component.get("position") if isinstance(component.get("position"), dict) else {}
    base_x = float(position.get("x", 0) or 0)
    base_y = float(position.get("y", 0) or 0)
    points: list[tuple[float, float]] = []
    for point in raw_points:
        if not isinstance(point, dict):
            continue
        points.append((base_x + float(point.get("x", 0) or 0), base_y + float(point.get("y", 0) or 0)))
    if len(points) < 3:
        return

    x_scale = SLIDE_W_EMU / CANVAS_W
    y_scale = SLIDE_H_EMU / CANVAS_H
    builder = slide.shapes.build_freeform(points[0][0], points[0][1], scale=(x_scale, y_scale))
    builder.add_line_segments(points[1:], close=True)
    shape = builder.convert_to_shape(Emu(0), Emu(0))
    shape.shadow.inherit = False

    fill_info = component.get("fill") if isinstance(component.get("fill"), dict) else {}
    fill_color = fill_info.get("color")
    if fill_color:
        shape.fill.solid()
        shape.fill.fore_color.rgb = _rgb(fill_color, colors.get("card", "FFFFFF"))
        opacity = fill_info.get("opacity")
        if isinstance(opacity, (int, float)) and not isinstance(opacity, bool) and opacity < 1:
            _set_fill_alpha(shape, float(opacity))
    else:
        shape.fill.background()

    stroke_info = component.get("stroke") if isinstance(component.get("stroke"), dict) else {}
    stroke_color = stroke_info.get("color")
    if stroke_color:
        shape.line.color.rgb = _rgb(stroke_color, colors.get("stroke", "000000"))
        width_px = stroke_info.get("width", 1)
        try:
            shape.line.width = Pt(max(0.25, float(width_px or 1)))
        except (TypeError, ValueError):
            shape.line.width = Pt(1)
    else:
        shape.line.fill.background()


# ---------------------------------------------------------------------------
# Drawing: images (static/*.png, *.jpg under the theme's own folder)
# ---------------------------------------------------------------------------

def _render_image(slide, component: dict, theme_id: str, item: dict | None = None):
    """Render only an order-bound fetched image into a declared image slot."""
    item = item or {}
    source = item.get("image_path")
    stream = None
    if not source:
        data_uri = str(item.get("image_url") or "")
        if data_uri.startswith("data:image/jpeg;base64,"):
            try:
                stream = io.BytesIO(base64.b64decode(data_uri.split(",", 1)[1], validate=True))
                source = stream
            except (ValueError, TypeError):
                return None
    if not source:
        # Existing Presenton stock/placeholder image nodes remain untouched;
        # a missing Pexels result must never change template geometry/content.
        return None
    x, y, w, h = _get_box(component)
    picture = slide.shapes.add_picture(
        source, Emu(_emu_x(x)), Emu(_emu_y(y)), Emu(_emu_w(w)), Emu(_emu_h(h)),
    )
    try:
        if isinstance(source, str):
            with Image.open(source) as image:
                source_ratio = image.width / max(1, image.height)
        else:
            source.seek(0)
            with Image.open(source) as image:
                source_ratio = image.width / max(1, image.height)
            source.seek(0)
        target_ratio = w / max(0.01, h)
        if source_ratio > target_ratio:
            crop = (1 - target_ratio / source_ratio) / 2
            picture.crop_left = picture.crop_right = crop
        elif source_ratio < target_ratio:
            crop = (1 - source_ratio / target_ratio) / 2
            picture.crop_top = picture.crop_bottom = crop
    except (OSError, ValueError, TypeError):
        log.warning("presenton_image_crop_failed theme=%s", theme_id, exc_info=True)
    return picture


# ---------------------------------------------------------------------------
# Drawing: text containers (title / subtitle / body / bullets)
# ---------------------------------------------------------------------------

def _content_for_role(role: str, item: dict) -> Any:
    if role == "title":
        return str(item.get("title") or item.get("topic") or "").strip()
    if role == "subtitle":
        return str(item.get("subtitle") or item.get("lead") or item.get("key_message") or "").strip()
    if role == "body":
        return str(item.get("body") or item.get("key_message") or "").strip()
    if role == "bullets":
        cards = item.get("cards") or []
        if isinstance(cards, list) and cards:
            rendered_cards = []
            for card in cards[:4]:
                if not isinstance(card, dict):
                    continue
                icon = str(card.get("icon") or "•").strip()
                heading = str(card.get("heading") or "").strip()
                body = str(card.get("body") or "").strip()
                metric = str(card.get("metric_or_badge") or "").strip()
                if heading and body:
                    prefix = f"{icon} {heading}"
                    if metric:
                        prefix += f" · {metric}"
                    rendered_cards.append(f"{prefix} — {body}")
            if rendered_cards:
                return rendered_cards
        return [str(value).strip() for value in (item.get("bullets") or []) if str(value).strip()]
    return ""


def _text_color_for(component: dict, colors: dict) -> str:
    style = component.get("style") if isinstance(component.get("style"), dict) else {}
    color_key = style.get("color")
    if isinstance(color_key, str) and colors.get(color_key):
        return colors[color_key]
    surface = component.get("surface") or component.get("on")
    if surface == "primary":
        return colors.get("primary_text") or colors.get("background_text") or "000000"
    return colors.get("background_text") or colors.get("primary_text") or "000000"


def _fit_font_size(text_length: int, base: float) -> float:
    """Shrink-on-length heuristic, mirrored from pptx_native._add_text for parity."""
    if text_length > 260:
        return min(base, 13.5)
    if text_length > 180:
        return min(base, 15)
    if text_length > 120:
        return min(base, 16)
    return base


def _render_text_block(slide, component: dict, role: str, item: dict, colors: dict, font_family: str):
    content = _content_for_role(role, item)
    if not content:
        return None
    x, y, w, h = _get_box(component)
    box = slide.shapes.add_textbox(Emu(_emu_x(x)), Emu(_emu_y(y)), Emu(_emu_w(w)), Emu(_emu_h(h)))
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    frame.margin_left = Emu(36000)
    frame.margin_right = Emu(36000)
    frame.margin_top = Emu(18000)
    frame.margin_bottom = Emu(18000)

    style = component.get("style") if isinstance(component.get("style"), dict) else {}
    align_name = str(style.get("align") or ("center" if role == "title" else "left")).casefold()
    align = {"center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}.get(align_name, PP_ALIGN.LEFT)
    base_size = float(style.get("font_size") or _DEFAULT_FONT_PT.get(role, 16.0))
    bold = bool(style.get("bold", role in {"title", "subtitle"}))
    color_hex = _text_color_for(component, colors)

    if role == "bullets":
        values = list(content)[:10]
        for index, value in enumerate(values):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            paragraph.alignment = align
            paragraph.space_before = Pt(0 if index == 0 else 6)
            paragraph.space_after = Pt(0)
            run = paragraph.add_run()
            run.text = f"• {value}"
            run.font.name = font_family
            run.font.size = Pt(_fit_font_size(len(value), base_size))
            run.font.bold = False
            run.font.color.rgb = _rgb(color_hex)
    else:
        text = str(content)
        paragraph = frame.paragraphs[0]
        paragraph.alignment = align
        run = paragraph.add_run()
        run.text = text
        run.font.name = font_family
        run.font.size = Pt(_fit_font_size(len(text), base_size))
        run.font.bold = bold
        run.font.color.rgb = _rgb(color_hex)
    return box


def _iter_text_elements(elements):
    """Yield semantic and imported text nodes in stable visual/template order."""
    for element in elements:
        if not isinstance(element, dict):
            continue
        kind = str(element.get("type") or "").casefold()
        if kind in _TEXT_ROLES or kind == "text":
            yield element
        if kind in {"group", "flex"}:
            children = element.get("children") if isinstance(element.get("children"), list) else []
            yield from _iter_text_elements(children)


def _bullet_parts(value: Any) -> tuple[str, str]:
    """Split one content bullet into a short card heading and its explanation."""
    text = " ".join(str(value or "").split())
    if not text:
        return "", ""
    for separator in (" — ", " – ", " —", ": ", "：", "\n"):
        if separator in text:
            left, right = text.split(separator, 1)
            if left.strip() and right.strip():
                return left.strip()[:90], right.strip()[:360]
    sentence_end = next((pos for pos in (text.find(". "), text.find("! "), text.find("? ")) if pos > 0), -1)
    if sentence_end > 0:
        return text[:sentence_end + 1].strip()[:90], text[sentence_end + 2:].strip()[:360]
    return text[:90], text[90:450].strip()


def _prepare_text_replacements(components: list[dict], item: dict, index: int,
                               total: int, topic: str) -> dict[int, str | None]:
    """Map each template text box to one content slot; unmapped demo text is blank."""
    nodes = []
    for component in components:
        elements = component.get("elements") if isinstance(component.get("elements"), list) else None
        nodes.extend(list(_iter_text_elements(elements if elements is not None else [component])))
    grouped: dict[str, list[dict]] = {}
    for node in nodes:
        kind = str(node.get("type") or "").casefold()
        name = str(node.get("name") or kind).strip().casefold()
        grouped.setdefault(name, []).append(node)

    bullets = [" ".join(str(value).split()) for value in (item.get("bullets") or []) if str(value).strip()]
    parts = [_bullet_parts(value) for value in bullets]
    body = str(item.get("body") or item.get("key_message") or item.get("subtitle") or "").strip()
    if not body and bullets:
        body = " ".join(bullets[:3])
    is_thanks = index == total
    closing_summary = body or (bullets[-1] if bullets else "") or f"{topic} bo‘yicha asosiy xulosa."
    if is_thanks:
        closing_summary = f"{topic}. {closing_summary}".strip()

    replacements: dict[int, str | None] = {}
    title_names = {"title", "main_title", "headline", "primary_title", "slide_title"}
    heading_tokens = ("card_heading", "item_heading", "step_heading", "feature_heading",
                      "metric_heading", "trend_heading", "summary_card_heading", "process_heading")
    value_tokens = ("card_value", "card_metric", "metric_value", "featured_metric_value",
                    "featured_card_value", "card_primary_value", "card_secondary_value",
                    "metric_status", "item_marker", "step_number", "step_label", "step_top_label")
    description_tokens = ("description", "summary", "body", "lead", "key_message")
    contact_tokens = ("contact", "email", "phone", "website", "url", "metadata", "prepared_for",
                      "client_name", "reporting_period", "date", "location", "property_type")

    for name, group in grouped.items():
        for slot_index, node in enumerate(group):
            kind = str(node.get("type") or "").casefold()
            replacement: str | None = ""
            if is_thanks and name == "closing_title":
                replacement = "E’tiboringiz uchun rahmat!"
            elif is_thanks and name == "closing_description":
                replacement = closing_summary[:360]
            elif is_thanks and name == "process_title":
                replacement = "Yakuniy xulosa"
            elif name in title_names or name in {"closing_title", "process_title"}:
                replacement = str(item.get("title") or topic).strip()[:180]
            elif name in {"subtitle", "sub_title", "subheading"}:
                replacement = str(item.get("subtitle") or item.get("key_message") or body).strip()[:360]
            elif name in {"body", "summary", "summary_description", "description",
                          "slide_description", "overview_description", "supporting_description",
                          "closing_description", "trend_description"}:
                replacement = (closing_summary if is_thanks else body or " ".join(bullets[:3]))[:500]
            elif name in {"bullets", "bullet", "bullet_points"} or kind == "bullets":
                if len(group) > 1:
                    replacement = bullets[slot_index] if slot_index < len(bullets) else ""
                else:
                    replacement = "\n".join(bullets[:6])
            elif any(token in name for token in heading_tokens):
                replacement = parts[slot_index][0] if slot_index < len(parts) else ""
                if len(group) == 1 and not replacement and item.get("title"):
                    replacement = str(item.get("title"))
            elif any(token in name for token in value_tokens):
                # Number/metric slots are independent visual markers, not copies
                # of the card heading; content itself lives in heading/description.
                replacement = f"{slot_index + 1:02d}" if len(group) > 1 else ""
            elif any(token in name for token in ("card_description", "item_description",
                                                   "step_description", "feature_description",
                                                   "summary_card_description")):
                replacement = parts[slot_index][1] if slot_index < len(parts) else ""
                if len(group) == 1 and not replacement:
                    replacement = body
            elif any(token in name for token in contact_tokens):
                # Imported contact/metadata is user-specific demo data, never slide content.
                replacement = str(item.get(name) or "").strip()
            elif name in {"row_label_heading", "column_heading", "cell_value", "row_label"}:
                replacement = ""
            # All other names intentionally remain empty. Never fall back to raw template copy.
            replacements[id(node)] = replacement if replacement and not (is_thanks and name.startswith(("step_", "card_"))) else ""

    # Imported Presenton text nodes often have generated names such as
    # "text_17" instead of semantic roles. Bind those nodes by their source
    # sample text and stable visual order; never let template copy leak through.
    content_slots = [
        str(item.get("title") or topic or "").strip(),
        str(item.get("subtitle") or item.get("key_message") or body or "").strip(),
        *[part[0] or bullet for part, bullet in zip(parts, bullets)],
        *[part[1] for part in parts if part[1]],
    ]
    slot_cursor = 0
    known_names = title_names | {
        "closing_title", "process_title", "subtitle", "sub_title", "subheading",
        "body", "summary", "summary_description", "description", "slide_description",
        "overview_description", "supporting_description", "closing_description",
        "trend_description", "bullets", "bullet", "bullet_points", "row_label_heading",
        "column_heading", "cell_value", "row_label",
    }
    known_names.update(contact_tokens)
    for node in nodes:
        node_id = id(node)
        if replacements.get(node_id):
            continue
        name = str(node.get("name") or node.get("type") or "").strip().casefold()
        sample = str(node.get("text") or node.get("content") or node.get("value") or "").strip()
        if name in known_names or not sample:
            continue
        sample_folded = sample.casefold()
        if sample_folded in {"john doe", "jd"}:
            replacement = str(item.get("author") or item.get("presenter") or "").strip()
        elif sample_folded in {"december 2025", "december 2024"}:
            replacement = str(item.get("date") or "").strip()
        elif sample_folded in {"product overview", "solutions", "table of contents"}:
            replacement = content_slots[slot_cursor] if slot_cursor < len(content_slots) else ""
            slot_cursor += 1
        else:
            replacement = content_slots[slot_cursor] if slot_cursor < len(content_slots) else ""
            slot_cursor += 1
        replacements[node_id] = replacement[:500] if replacement else ""

    return replacements


def _render_presenton_element(slide, element: dict, item: dict, theme_id: str, colors: dict,
                              font_family: str, replacements: dict[int, str | None],
                              parent_x: float = 0.0, parent_y: float = 0.0) -> int:
    """Render one Presenton element, recursively preserving nested groups."""
    if not isinstance(element, dict):
        return 0
    position = element.get("position") if isinstance(element.get("position"), dict) else {}
    x = parent_x + float(position.get("x", 0) or 0)
    y = parent_y + float(position.get("y", 0) or 0)
    kind = str(element.get("type") or "").casefold()
    if kind in {"group", "flex"}:
        children = element.get("children") if isinstance(element.get("children"), list) else []
        direction = str(element.get("direction") or "column").casefold()
        gap = float(element.get("gap", 0) or 0)
        cursor = 0.0
        count = 0
        for child in children:
            if not isinstance(child, dict):
                continue
            child_position = child.get("position") if isinstance(child.get("position"), dict) else None
            child_size = child.get("size") if isinstance(child.get("size"), dict) else {}
            if kind == "flex" and child_position is None:
                child_x = x + (cursor if direction == "row" else 0.0)
                child_y = y + (cursor if direction != "row" else 0.0)
            else:
                child_x, child_y = x, y
            count += _render_presenton_element(
                slide, child, item, theme_id, colors, font_family, replacements, child_x, child_y
            )
            if kind == "flex":
                extent_key = "width" if direction == "row" else "height"
                cursor += float(child_size.get(extent_key, 0) or 0) + gap
        return count
    if kind in _TEXT_ROLES:
        value = replacements.get(id(element), "")
        if not value:
            return 0
        text_component = dict(element)
        text_component["position"] = {"x": x, "y": y}
        local_item = dict(item)
        if kind == "title":
            local_item["title"] = value
        elif kind == "subtitle":
            local_item["subtitle"] = value
        elif kind == "body":
            local_item["body"] = value
        elif kind == "bullets":
            local_item["bullets"] = [value] if isinstance(value, str) else value
        _render_text_block(slide, text_component, kind, local_item, colors, font_family)
        return 1
    if kind == "vector":
        vector = dict(element)
        vector["position"] = {"x": x, "y": y}
        _render_vector(slide, vector, colors)
        return 1
    if kind in {"image", "picture"}:
        image_component = dict(element)
        image_component["position"] = {"x": x, "y": y}
        picture = _render_image(slide, image_component, theme_id, item)
        return 1 if picture is not None else 0
    if kind == "text":
        text_value = replacements.get(id(element), "")
        if not text_value:
            return 0
        size = element.get("size") if isinstance(element.get("size"), dict) else {}
        width, height = float(size.get("width", 0) or 0), float(size.get("height", 0) or 0)
        if width <= 0 or height <= 0:
            return 0
        box = slide.shapes.add_textbox(Emu(_emu_x(x)), Emu(_emu_y(y)), Emu(_emu_w(width)), Emu(_emu_h(height)))
        frame = box.text_frame
        frame.clear()
        frame.word_wrap = True
        frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
        frame.margin_left = Emu(18000)
        frame.margin_right = Emu(18000)
        frame.margin_top = Emu(9000)
        frame.margin_bottom = Emu(9000)
        alignment = element.get("alignment") if isinstance(element.get("alignment"), dict) else {}
        align_name = str(alignment.get("horizontal") or "left").casefold()
        paragraph = frame.paragraphs[0]
        paragraph.alignment = {"center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}.get(align_name, PP_ALIGN.LEFT)
        paragraph.space_before = Pt(0)
        paragraph.space_after = Pt(0)
        font = element.get("font") if isinstance(element.get("font"), dict) else {}
        default_family = str(font.get("family") or "Aptos")
        default_size = float(font.get("size", 18) or 18) * 0.75
        default_color = str(font.get("color") or colors.get("background_text") or "000000")
        run = paragraph.add_run()
        run.text = text_value
        run.font.name = default_family
        run.font.size = Pt(_fit_font_size(len(text_value), default_size))
        run.font.bold = bool(font.get("bold", False))
        run.font.color.rgb = _rgb(default_color)
        return 1
    return 0


def _render_layout_component(slide, component: dict, item: dict, theme_id: str, colors: dict,
                            font_family: str, replacements: dict[int, str | None]) -> int:
    """Render a positioned layout component and its actual element tree."""
    position = component.get("position") if isinstance(component.get("position"), dict) else {}
    base_x, base_y = float(position.get("x", 0) or 0), float(position.get("y", 0) or 0)
    elements = component.get("elements") if isinstance(component.get("elements"), list) else None
    if elements is None:
        # Older/normalized fixtures expose vector and semantic text nodes
        # directly in components; production Presenton exports nest them
        # under each component's elements array.
        elements = [component] if component.get("type") else []
    return sum(
        _render_presenton_element(slide, element, item, theme_id, colors, font_family,
                                  replacements, base_x, base_y)
        for element in elements
    )


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def render_slide(slide, item: dict, index: int, total: int, theme_id: str, template: dict, topic: str, prepared_layouts: dict | None = None, used_layout_ids: set[str] | None = None, previous_layout_id: str | None = None) -> str:
    """Draw one slide's content from ``template``'s best-matching layout.

    ``item`` is the same normalized per-slide dict ``pptx_native`` builds
    for its own archetype renderers (title/bullets/body/comparison_sides/
    etc. fields); only its content is used here, never its geometry --
    every position comes from the template.

    Raises :class:`LayoutNotFoundError` (the only expected failure) when
    ``template`` has no layouts at all; nothing is drawn on the slide
    before that check runs. Errors while drawing one component are caught
    and logged individually and do not abort the rest of the slide.
    """
    gamma_layout_map = {
        "hero_title": "title",
        "split_image_text": "visual_story",
        "bento_grid": "two_column",
        "big_stats": "chart",
        "comparison_columns": "comparison",
        "timeline_steps": "timeline",
        "key_takeaway_quote": "quote",
    }
    archetype = str(
        item.get("selected_archetype")
        or (item.get("layout_plan") or {}).get("selected_archetype")
        or item.get("layout_type")
        or item.get("role")
        or "single_focus"
    )
    archetype = gamma_layout_map.get(archetype, archetype)
    has_image = bool(item.get("image_path") or item.get("image_url"))
    if has_image and archetype not in {"title", "thanks"}:
        archetype = "visual_story"
    elif archetype == "visual_story" and not has_image:
        archetype = "two_column"
    elif archetype == "quote" and not (item.get("quote") or item.get("body")):
        archetype = "two_column"
    used_ids = used_layout_ids if used_layout_ids is not None else set()
    layout = select_layout(template, archetype, exclude_ids=used_ids)
    if str(layout.get("id") or "") in used_ids:
        # Start a fresh rotation, but never repeat the immediately preceding
        # layout when the template provides at least one alternative.
        used_ids.clear()
        excluded = {previous_layout_id} if previous_layout_id else set()
        layout = select_layout(template, archetype, exclude_ids=excluded)
    layout_id = str(layout.get("id") or "")
    if previous_layout_id and layout_id == previous_layout_id:
        alternatives = [
            candidate for candidate in template.get("layouts", [])
            if isinstance(candidate, dict) and str(candidate.get("id") or "") != previous_layout_id
        ]
        if alternatives:
            layout = select_layout(template, archetype, exclude_ids={previous_layout_id})
            layout_id = str(layout.get("id") or "")
    used_ids.add(layout_id)
    components = _component_items(layout)

    theme = template.get("theme") if isinstance(template.get("theme"), dict) else {}
    colors = theme.get("colors") if isinstance(theme.get("colors"), dict) else {}
    fonts = theme.get("fonts")
    font_family = "Aptos"
    if isinstance(fonts, dict):
        text_font = fonts.get("textFont") if isinstance(fonts.get("textFont"), dict) else {}
        font_family = str(text_font.get("name") or fonts.get("body") or fonts.get("primary") or fonts.get("family") or "Aptos")
    elif isinstance(fonts, str) and fonts.strip():
        font_family = fonts.strip()

    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = _rgb(colors.get("background", "FFFFFF"))

    content_item = dict(item)
    if archetype == "title" and not str(content_item.get("title") or "").strip():
        content_item["title"] = topic

    if index == total:
        content_item["title"] = "E’tiboringiz uchun rahmat!"
        content_item["body"] = str(content_item.get("body") or content_item.get("key_message") or "").strip()
        if not content_item["body"]:
            content_item["body"] = f"{topic}. Biznes reja bo‘yicha asosiy xulosalar va takliflar taqdim etildi."
        content_item["bullets"] = []

    text_replacements = _prepare_text_replacements(components, content_item, index, total, topic)
    rendered_elements = 0
    for component in components:
        try:
            rendered_elements += _render_layout_component(
                slide, component, content_item, theme_id, colors, font_family, text_replacements
            )
        except Exception:
            log.warning("presenton_component_render_failed layout=%s component=%s",
                        layout.get("id"), component.get("id"), exc_info=True)
    if rendered_elements == 0:
        raise LayoutNotFoundError(f"'{layout.get('id')}' layoutida render qilinadigan element topilmadi.")

    # Keep every imported object within the presentation's physical canvas.
    presentation = slide.part.package.presentation_part.presentation
    slide_width, slide_height = int(presentation.slide_width), int(presentation.slide_height)
    for shape in slide.shapes:
        left = max(0, min(int(shape.left), slide_width - 1))
        top = max(0, min(int(shape.top), slide_height - 1))
        width = max(1, min(int(shape.width), slide_width - left))
        height = max(1, min(int(shape.height), slide_height - top))
        if (left, top, width, height) != (
            int(shape.left), int(shape.top), int(shape.width), int(shape.height)
        ):
            shape.left, shape.top = Emu(left), Emu(top)
            shape.width, shape.height = Emu(width), Emu(height)
    return layout_id
