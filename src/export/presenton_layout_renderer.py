"""Element-level Presenton template renderer for editable native PowerPoint output.

Only the selected template JSON is loaded per export. Coordinates are authored on a
1280x720 canvas and converted proportionally to the 13.333x7.5 inch slide.
"""
from __future__ import annotations

import gc
import json
import logging
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches, Pt

from quality_engine import apply_quality_pass

log = logging.getLogger("tez-slayd.presenton-pptx")

CANVAS_WIDTH = 1280.0
CANVAS_HEIGHT = 720.0
SLIDE_WIDTH_IN = 13.333333
SLIDE_HEIGHT_IN = 7.5
EMU_PER_INCH = 914400


def px_to_emu(value: float, axis: str = "x") -> int:
    """Convert 1280x720 template pixels to widescreen EMU coordinates."""
    extent = CANVAS_WIDTH if axis.lower() in {"x", "width", "w"} else CANVAS_HEIGHT
    slide_extent = SLIDE_WIDTH_IN if extent == CANVAS_WIDTH else SLIDE_HEIGHT_IN
    return round(float(value) * slide_extent / extent * EMU_PER_INCH)


def _color(value: Any, default: str = "000000") -> RGBColor:
    raw = str(value or default).strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6:
        raw = default
    try:
        return RGBColor.from_string(raw.upper())
    except ValueError:
        return RGBColor.from_string(default)


def _theme_palette(template: dict) -> dict[str, str]:
    colors = ((template.get("theme") or {}).get("colors") or {})
    return {
        "primary": str(colors.get("primary", "#000000")),
        "background": str(colors.get("background", "#FFFFFF")),
        "card": str(colors.get("card", "#F2F2F2")),
        "stroke": str(colors.get("stroke", "#CCCCCC")),
        "primary_text": str(colors.get("primary_text", "#000000")),
        "background_text": str(colors.get("background_text", "#000000")),
        **{f"graph_{i}": str(colors.get(f"graph_{i}", "#777777")) for i in range(10)},
    }


def _slide_text(slide_data: dict, name: str, fallback: str = "") -> str:
    key = (name or "").lower()
    if key in {"title", "main_title", "heading", "slide_title"}:
        return str(slide_data.get("title") or fallback)
    if key in {"subtitle", "description", "body", "summary", "lead", "content"}:
        return str(slide_data.get("subtitle") or slide_data.get("body")
                   or slide_data.get("lead") or fallback)
    if key in {"bullets", "bullet_list", "points", "list"}:
        values = slide_data.get("bullets") or []
        return "\\n".join(str(v.get("text") or v.get("content") or "") if isinstance(v, dict) else str(v)
                           for v in values)
    if key.startswith("bullet") or key.startswith("point_"):
        try:
            index = int(key.rsplit("_", 1)[-1]) - 1
            values = slide_data.get("bullets") or []
            value = values[index]
            return str(value.get("text") or value.get("content") or "") if isinstance(value, dict) else str(value)
        except (ValueError, IndexError, TypeError):
            return fallback
    return fallback


def _fit_font(text: str, width: float, height: float, base: float) -> float:
    """Conservative font-size fit estimate for editable text frames."""
    if not text:
        return base
    chars_per_line = max(8.0, width / max(4.0, base * 0.52))
    lines = sum(max(1, __import__("math").ceil(len(part) / chars_per_line))
                for part in text.splitlines())
    estimated_lines = max(lines, __import__("math").ceil(len(text) / chars_per_line))
    max_lines = max(1.0, height / max(8.0, base * 1.22))
    if estimated_lines <= max_lines:
        return base
    return max(7.0, base * min(1.0, max_lines / estimated_lines))


def _element_box(element: dict, parent_x: float, parent_y: float):
    pos = element.get("position") or {}
    size = element.get("size") or {}
    x = parent_x + float(pos.get("x", 0) or 0)
    y = parent_y + float(pos.get("y", 0) or 0)
    w = float(size.get("width", element.get("width", 0)) or 0)
    h = float(size.get("height", element.get("height", 0)) or 0)
    return x, y, w, h


def _add_text(slide, element: dict, data: dict, x: float, y: float,
              width: float, height: float, default_font: str, palette: dict):
    runs = element.get("runs") or []
    original = "".join(str(run.get("text", "")) for run in runs if isinstance(run, dict))
    name = str(element.get("name") or "")
    text = _slide_text(data, name, original)
    if not text and name.lower() in {"title", "main_title", "heading"}:
        text = str(data.get("title") or "")
    if not text:
        return
    font_cfg = (runs[0].get("font") if runs and isinstance(runs[0], dict) else None) or element.get("font") or {}
    family = str(font_cfg.get("family") or default_font or "Aptos")
    size = float(font_cfg.get("size") or 18)
    size = _fit_font(text, width, height, size)
    alignment = element.get("alignment") or {}
    horizontal = str(alignment.get("horizontal") or "left").lower()
    vertical = str(alignment.get("vertical") or "top").lower()
    align = {"center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}.get(horizontal, PP_ALIGN.LEFT)
    valign = {"middle": MSO_ANCHOR.MIDDLE, "center": MSO_ANCHOR.MIDDLE,
              "bottom": MSO_ANCHOR.BOTTOM}.get(vertical, MSO_ANCHOR.TOP)
    box = slide.shapes.add_textbox(px_to_emu(x, "x"), px_to_emu(y, "y"),
                                   px_to_emu(width, "width"), px_to_emu(height, "height"))
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    frame.vertical_anchor = valign
    frame.margin_left = Inches(0.025)
    frame.margin_right = Inches(0.025)
    frame.margin_top = Inches(0.01)
    frame.margin_bottom = Inches(0.01)
    paragraph = frame.paragraphs[0]
    paragraph.alignment = align
    paragraph.space_before = Pt(0)
    paragraph.space_after = Pt(0)
    run = paragraph.add_run()
    run.text = text
    run.font.name = family
    run.font.size = Pt(size)
    run.font.bold = bool(font_cfg.get("bold", False))
    run.font.italic = bool(font_cfg.get("italic", False))
    run.font.underline = bool(font_cfg.get("underline", False))
    run.font.color.rgb = _color(font_cfg.get("color"), palette["primary_text"].lstrip("#"))


def _add_vector(slide, element: dict, x: float, y: float, palette: dict):
    points = element.get("points") or []
    if len(points) < 2:
        return
    coords = [(px_to_emu(x + float(p.get("x", 0)), "x"),
               px_to_emu(y + float(p.get("y", 0)), "y"))
              for p in points if isinstance(p, dict)]
    if len(coords) < 2:
        return
    shape = str(element.get("shape") or "polygon").lower()
    stroke = element.get("stroke") or {}
    fill = element.get("fill") or {}
    if shape == "polygon" and len(coords) >= 3:
        builder = slide.shapes.build_freeform(coords[0][0], coords[0][1], scale=1)
        builder.add_line_segments(coords[1:], close=bool(element.get("closed", True)))
        vector = builder.convert_to_shape()
        if fill and fill.get("color"):
            vector.fill.solid()
            vector.fill.fore_color.rgb = _color(fill.get("color"))
        else:
            vector.fill.background()
    else:
        builder = slide.shapes.build_freeform(coords[0][0], coords[0][1], scale=1)
        builder.add_line_segments(coords[1:], close=False)
        vector = builder.convert_to_shape()
        vector.fill.background()
    if stroke and stroke.get("color"):
        vector.line.color.rgb = _color(stroke.get("color"))
        vector.line.width = Pt(float(stroke.get("width") or 1))
    else:
        vector.line.fill.background()


def _add_image(slide, element: dict, x: float, y: float, width: float,
               height: float, template_dir: Path):
    raw = str(element.get("data") or "")
    if not raw or raw.startswith("/static/images/") or "replaceable_template_image" in raw:
        return
    path = (template_dir / raw.removeprefix("static/")).resolve()
    root = template_dir.resolve()
    if root not in path.parents or not path.is_file():
        return
    try:
        slide.shapes.add_picture(str(path), px_to_emu(x, "x"), px_to_emu(y, "y"),
                                 width=px_to_emu(width, "width"),
                                 height=px_to_emu(height, "height"))
    except Exception:
        log.debug("Presenton image skipped: %s", raw, exc_info=True)


def _render_element(slide, element: dict, parent_x: float, parent_y: float,
                    data: dict, template_dir: Path, default_font: str,
                    palette: dict, depth: int = 0):
    if depth > 12 or not isinstance(element, dict):
        return
    x, y, width, height = _element_box(element, parent_x, parent_y)
    kind = str(element.get("type") or "").lower()
    if kind in {"group", "flex"}:
        children = element.get("children") or []
        direction = str(element.get("direction") or "column").lower()
        cursor = 0.0
        gap = float(element.get("gap") or 0)
        for child in children:
            child_pos = child.get("position") if isinstance(child, dict) else None
            child_has_pos = isinstance(child_pos, dict) and ("x" in child_pos or "y" in child_pos)
            if child_has_pos:
                _render_element(slide, child, x, y, data, template_dir, default_font, palette, depth + 1)
            else:
                child_size = child.get("size") or {}
                child_w = float(child_size.get("width", 0) or 0)
                child_h = float(child_size.get("height", 0) or 0)
                offset_x, offset_y = (cursor, 0) if direction == "row" else (0, cursor)
                proxy = dict(child)
                proxy["position"] = {"x": offset_x, "y": offset_y}
                _render_element(slide, proxy, x, y, data, template_dir, default_font, palette, depth + 1)
                cursor += (child_w if direction == "row" else child_h) + gap
        return
    if kind == "text":
        _add_text(slide, element, data, x, y, width, height, default_font, palette)
    elif kind == "vector":
        _add_vector(slide, element, x, y, palette)
    elif kind == "image":
        _add_image(slide, element, x, y, width, height, template_dir)
    elif kind in {"rect", "rectangle"}:
        shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, px_to_emu(x, "x"),
                                       px_to_emu(y, "y"), px_to_emu(width, "width"),
                                       px_to_emu(height, "height"))
        shape.fill.solid()
        shape.fill.fore_color.rgb = _color((element.get("fill") or {}).get("color"),
                                            palette["card"].lstrip("#"))
        shape.line.fill.background()


def _score_layout(layout: dict, data: dict, index: int, total: int) -> int:
    text = (str(layout.get("id", "")) + " " + str(layout.get("description", ""))).lower()
    role = str(data.get("role") or "").lower()
    if role in {"", "content"}:
        role = str(data.get("selected_archetype") or data.get("layout_type")
                   or data.get("intent") or role).lower()
    title = index == 0 or role in {"title", "title_slide", "cover"}
    final = index == total - 1 or role in {"thanks", "final", "closing"}
    if title:
        return 100 if any(word in text for word in ("cover", "title", "opening")) else 0
    if final:
        return 100 if any(word in text for word in ("closing", "thank", "conclusion", "final")) else 0
    if role in {"agenda", "table_of_contents", "outline"}:
        return 100 if any(word in text for word in ("overview", "agenda", "contents", "roadmap")) else 0
    if role in {"comparison", "two_column"}:
        return 100 if any(word in text for word in ("comparison", "versus", "side-by-side")) else 0
    if role in {"chart", "table", "metrics", "data_table"}:
        return 100 if any(word in text for word in ("chart", "table", "metric", "data", "dashboard")) else 0
    if role in {"timeline", "process"}:
        return 100 if any(word in text for word in ("timeline", "process", "step", "sequence")) else 0
    if role in {"list", "agenda"}:
        return 100 if any(word in text for word in ("list", "overview", "item", "feature")) else 0
    if role in {"introduction", "intro"}:
        return 100 if any(word in text for word in ("introduction", "intro", "overview", "context", "background")) else 0
    if role in {"references", "bibliography", "sources"}:
        return 100 if any(word in text for word in ("reference", "bibliography", "source", "citation")) else 0
    if role in {"conclusion", "summary"}:
        return 100 if any(word in text for word in ("conclusion", "summary", "key takeaway", "insight")) else 0
    if role in {"content", "single_focus", "introduction"}:
        if any(word in text for word in ("cover", "title slide", "thank you", "closing")):
            return 0
        return 80 if any(word in text for word in ("content", "section", "detail", "feature", "story", "card")) else 10
    return 1


def select_layout(template: dict, slide_data: dict, index: int, total: int) -> dict:
    layouts = template.get("layouts") or []
    if not layouts:
        raise ValueError("Presenton template does not define layouts")
    return max(layouts, key=lambda item: _score_layout(item, slide_data, index, total))


def render_presenton_pptx(slides: list[dict], theme_id: str, topic: str,
                          template_root: Path | None = None,
                          return_quality_report: bool = False) -> bytes | tuple[bytes, dict]:
    """Render selected Presenton layout/component tree into editable PPTX bytes."""
    root = template_root or Path(__file__).resolve().parents[1] / "templates" / "presenton"
    template_dir = (root / theme_id).resolve()
    template_path = template_dir / "template.json"
    if not template_path.is_file():
        raise FileNotFoundError(template_path)
    # Load only this theme's full template during this export operation.
    template = json.loads(template_path.read_text(encoding="utf-8"))
    if not isinstance(template, dict) or not isinstance(template.get("layouts"), list):
        raise ValueError("Invalid Presenton template schema")
    if not slides:
        raise ValueError("Presenton export requires at least one slide")
    palette = _theme_palette(template)
    fonts = ((template.get("theme") or {}).get("fonts") or {})
    default_font = str((fonts.get("textFont") or {}).get("name") or "Aptos")
    presentation = Presentation()
    presentation.slide_width = Inches(SLIDE_WIDTH_IN)
    presentation.slide_height = Inches(SLIDE_HEIGHT_IN)
    presentation.core_properties.title = str(topic)[:250]
    presentation.core_properties.author = "Tez Slayd"
    blank = presentation.slide_layouts[6]
    total = len(slides)
    for index, data in enumerate(slides):
        data = data if isinstance(data, dict) else {}
        layout = select_layout(template, data, index, total)
        slide = presentation.slides.add_slide(blank)
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = _color(palette["background"])
        for component in layout.get("components") or []:
            pos = component.get("position") or {}
            cx, cy = float(pos.get("x", 0) or 0), float(pos.get("y", 0) or 0)
            for element in component.get("elements") or []:
                _render_element(slide, element, cx, cy, data, template_dir,
                                default_font, palette)
        # Layouts sometimes carry top-level elements in addition to components.
        for element in layout.get("elements") or []:
            _render_element(slide, element, 0, 0, data, template_dir,
                            default_font, palette)
        # Never emit an entirely blank slide if the source layout has no editable text.
        if not any(getattr(shape, "has_text_frame", False) for shape in slide.shapes):
            box = slide.shapes.add_textbox(Inches(0.8), Inches(2.5), Inches(11.7), Inches(1.4))
            frame = box.text_frame
            frame.word_wrap = True
            frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
            frame.text = str(data.get("title") or topic)
            for paragraph in frame.paragraphs:
                for run in paragraph.runs:
                    run.font.name = default_font
                    run.font.size = Pt(30)
                    run.font.color.rgb = _color(palette["primary_text"])
    quality_report = apply_quality_pass(presentation, strict=False)
    output = __import__("io").BytesIO()
    presentation.save(output)
    result = output.getvalue()
    del presentation
    for reference in ("layout", "component", "element", "fonts"):
        try:
            if reference == "layout":
                del layout
            elif reference == "component":
                del component
            elif reference == "element":
                del element
            else:
                del fonts
        except UnboundLocalError:
            pass
    del template
    gc.collect()
    return (result, quality_report) if return_quality_report else result
