"""python-pptx yordamida PresentationOutline'dan .pptx fayl qurish."""

from __future__ import annotations

import logging
from io import BytesIO
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from quality_engine import apply_quality_pass
from src.generator.gemini import PresentationOutline

logger = logging.getLogger("tez-slayd.builder")

# --- Rang palitrasi ---
C_BG_DARK = RGBColor(0x1A, 0x1A, 0x2E)       # Qoʻngʻir-toʻq ko'k fon
C_ACCENT = RGBColor(0xE9, 0x4F, 0x37)         # Qizilga moyil to'q sariq
C_TITLE = RGBColor(0xFF, 0xFF, 0xFF)           # Oq
C_BODY = RGBColor(0xD0, 0xD0, 0xD0)           # Kulrang
C_BULLET_MARKER = RGBColor(0xE9, 0x4F, 0x37)  # Aksent

# --- Slide o'lcham (16:9) ---
SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)


# ---------------------------------------------------------------------------
# Yordamchi funksiyalar
# ---------------------------------------------------------------------------

def _clear_placeholder_text(slide) -> None:
    """Barcha placeholder'larni bo'shatadi."""
    for ph in slide.placeholders:
        try:
            ph.text = ""
        except Exception:
            pass


def _set_slide_bg(slide, color: RGBColor) -> None:
    from pptx.oxml.ns import qn
    import lxml.etree as etree

    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_textbox(slide, text: str, left, top, width, height,
                 font_size: int = 18, bold: bool = False,
                 color: RGBColor = C_BODY,
                 align: PP_ALIGN = PP_ALIGN.LEFT,
                 italic: bool = False) -> None:
    txb = slide.shapes.add_textbox(left, top, width, height)
    tf = txb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color


def _add_accent_line(slide, top, width_ratio: float = 0.12) -> None:
    """Sarlavha tagiga qisqa aksent chiziq qo'shadi."""
    from pptx.util import Emu
    line_w = int(SLIDE_W * width_ratio)
    line = slide.shapes.add_shape(
        1,  # MSO_SHAPE_TYPE.RECTANGLE
        Inches(0.6), top, line_w, Pt(4),
    )
    line.fill.solid()
    line.fill.fore_color.rgb = C_ACCENT
    line.line.fill.background()


# ---------------------------------------------------------------------------
# Slayd turlari
# ---------------------------------------------------------------------------

def _build_cover_slide(prs: Presentation, title: str, topic: str) -> None:
    slide_layout = prs.slide_layouts[6]  # Blank
    slide = prs.slides.add_slide(slide_layout)
    _set_slide_bg(slide, C_BG_DARK)

    # Markaziy katta sarlavha
    _add_textbox(
        slide, title,
        left=Inches(0.6), top=Inches(2.4),
        width=Inches(12.0), height=Inches(1.6),
        font_size=40, bold=True,
        color=C_TITLE, align=PP_ALIGN.CENTER,
    )
    # Aksent chiziq (markazda)
    from pptx.util import Emu
    line_w = Inches(2.0)
    line = slide.shapes.add_shape(
        1, (SLIDE_W - line_w) // 2, Inches(4.1), line_w, Pt(4)
    )
    line.fill.solid()
    line.fill.fore_color.rgb = C_ACCENT
    line.line.fill.background()

    # Mavzu tavsifi
    _add_textbox(
        slide, topic,
        left=Inches(0.6), top=Inches(4.3),
        width=Inches(12.0), height=Inches(0.8),
        font_size=18, bold=False,
        color=C_BODY, align=PP_ALIGN.CENTER, italic=True,
    )


def _build_content_slide(prs: Presentation, title: str, bullets: list[str]) -> None:
    slide_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(slide_layout)
    _set_slide_bg(slide, C_BG_DARK)

    # Sarlavha
    _add_textbox(
        slide, title,
        left=Inches(0.6), top=Inches(0.35),
        width=Inches(12.0), height=Inches(0.9),
        font_size=28, bold=True, color=C_TITLE,
    )
    # Aksent chiziq sarlavha tagida
    _add_accent_line(slide, top=Inches(1.3))

    # Bullet nuqtalar
    bullet_top = Inches(1.55)
    bullet_h = Inches(0.55)
    for i, bullet in enumerate(bullets[:6]):
        top = bullet_top + i * bullet_h
        # Marker nuqta
        dot = slide.shapes.add_shape(
            1, Inches(0.6), top + Inches(0.14), Pt(8), Pt(8)
        )
        dot.fill.solid()
        dot.fill.fore_color.rgb = C_BULLET_MARKER
        dot.line.fill.background()

        # Matn
        _add_textbox(
            slide, bullet,
            left=Inches(0.95), top=top,
            width=Inches(11.6), height=bullet_h,
            font_size=18, color=C_BODY,
        )


def _build_summary_slide(prs: Presentation, title: str, bullets: list[str]) -> None:
    """Xulosa slaydi — content slaydiga o'xshash lekin boshqacha aksent."""
    slide_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(slide_layout)
    _set_slide_bg(slide, C_BG_DARK)

    _add_textbox(
        slide, title,
        left=Inches(0.6), top=Inches(0.35),
        width=Inches(12.0), height=Inches(0.9),
        font_size=28, bold=True, color=C_ACCENT,
    )
    _add_accent_line(slide, top=Inches(1.3), width_ratio=0.18)

    bullet_top = Inches(1.55)
    bullet_h = Inches(0.55)
    for i, bullet in enumerate(bullets[:6]):
        top = bullet_top + i * bullet_h
        dot = slide.shapes.add_shape(
            1, Inches(0.6), top + Inches(0.14), Pt(8), Pt(8)
        )
        dot.fill.solid()
        dot.fill.fore_color.rgb = C_ACCENT
        dot.line.fill.background()
        _add_textbox(
            slide, bullet,
            left=Inches(0.95), top=top,
            width=Inches(11.6), height=bullet_h,
            font_size=18, color=C_BODY,
        )


def _build_thankyou_slide(prs: Presentation) -> None:
    slide_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(slide_layout)
    _set_slide_bg(slide, C_BG_DARK)

    _add_textbox(
        slide, "E'tiboringiz uchun rahmat!",
        left=Inches(0.6), top=Inches(2.8),
        width=Inches(12.0), height=Inches(1.2),
        font_size=36, bold=True,
        color=C_TITLE, align=PP_ALIGN.CENTER,
    )
    # Chiroyli aksent chiziq
    line_w = Inches(3.0)
    line = slide.shapes.add_shape(
        1, (SLIDE_W - line_w) // 2, Inches(4.1), line_w, Pt(4)
    )
    line.fill.solid()
    line.fill.fore_color.rgb = C_ACCENT
    line.line.fill.background()


# ---------------------------------------------------------------------------
# Asosiy funksiya
# ---------------------------------------------------------------------------

def build_presentation(outline: PresentationOutline) -> BytesIO:
    """PresentationOutline'dan .pptx yasaydi va BytesIO qaytaradi."""
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H

    slides = outline.slides
    total = len(slides)

    for idx, slide_data in enumerate(slides):
        is_first = idx == 0
        is_last = idx == total - 1
        is_summary = (not is_last) and (idx == total - 2)

        if is_first:
            # Muqova: sarlavha + mavzu nomi
            topic_line = outline.topic
            _build_cover_slide(prs, slide_data.title, topic_line)
        elif is_last:
            _build_thankyou_slide(prs)
        elif is_summary:
            _build_summary_slide(prs, slide_data.title, slide_data.bullets)
        else:
            _build_content_slide(prs, slide_data.title, slide_data.bullets)

    # Sifat tekshiruvi
    try:
        apply_quality_pass(prs)
    except Exception as exc:
        logger.warning("Quality pass xatosi (o'tkazib yuborildi): %s", exc)

    buf = BytesIO()
    prs.save(buf)
    buf.seek(0)
    logger.info("PPTX tayyor: mavzu=%r slaydlar=%d", outline.topic, total)
    return buf
