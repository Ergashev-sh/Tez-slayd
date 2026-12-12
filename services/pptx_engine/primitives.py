"""Reusable native PowerPoint primitives."""
from __future__ import annotations

from typing import Any

from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches, Pt


def hex_rgb(value: str) -> RGBColor:
    value = value.lstrip("#")
    if len(value) != 6:
        raise ValueError("PPTX rangi 6 belgili HEX bo‘lishi kerak.")
    return RGBColor.from_string(value.upper())


def fit_text(frame, text: str, *, max_size: float = 30.0, min_size: float = 10.0) -> float:
    """Fit text inside an existing PowerPoint text frame."""
    frame.clear()
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    length = len(text)
    size = max_size if length <= 55 else max(min_size, max_size * min(1.0, 55.0 / length))
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    paragraph = frame.paragraphs[0]
    run = paragraph.add_run()
    run.text = text
    run.font.size = Pt(size)
    return size


def add_text(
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
) :
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    frame.margin_left = frame.margin_right = Inches(0.04)
    frame.margin_top = frame.margin_bottom = Inches(0.02)
    paragraph = frame.paragraphs[0]
    paragraph.alignment = align
    run = paragraph.add_run()
    run.text = str(text if text is not None else "")
    run.font.name = "Aptos"
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = hex_rgb(color)
    return shape


def add_card(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    fill: str = "FFFFFF",
    border: str = "CBD5E1",
    rounded: bool = True,
):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = hex_rgb(fill)
    shape.line.color.rgb = hex_rgb(border)
    shape.line.width = Pt(1)
    return shape
