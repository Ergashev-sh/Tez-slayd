"""Reusable native PPTX primitives with safe text fitting."""
from __future__ import annotations
from pptx.enum.text import MSO_AUTO_SIZE, MSO_ANCHOR
from pptx.util import Inches, Pt


def fit_text(shape, text: str, *, font_name: str = "Aptos", size: float = 16,
             min_size: float = 8, max_chars_per_line: int = 52):
    """Fit text to a shape's existing bounds; PowerPoint performs final shrink-to-fit."""
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    frame.margin_left = Inches(.06)
    frame.margin_right = Inches(.06)
    frame.margin_top = Inches(.03)
    frame.margin_bottom = Inches(.03)
    value = str(text or "")
    lines = max(1, (len(value) + max_chars_per_line - 1) // max_chars_per_line)
    fitted = max(min_size, min(size, size * (1.0 / max(1.0, lines ** .18))))
    paragraph = frame.paragraphs[0]
    run = paragraph.add_run()
    run.text = value
    run.font.name = font_name
    run.font.size = Pt(fitted)
    return shape
