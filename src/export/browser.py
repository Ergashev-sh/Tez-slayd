"""Canonical HTML/CSS renderer with matching PDF and image-based PPTX exports."""
from __future__ import annotations

import io
import os
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.util import Inches
from pypdf import PdfReader
from playwright.async_api import async_playwright

from src.templates.slide_renderer import THEMES, render_deck_html

ROOT = Path(__file__).resolve().parents[2]
SLIDE_WIDTH_IN = 13.333333
SLIDE_HEIGHT_IN = 7.5


@dataclass(frozen=True)
class ExportedDeck:
    pptx: bytes
    pdf: bytes
    slide_count: int
    theme: str


def outline_to_render_slides(outline: Any) -> list[dict]:
    """Map Gemini's validated text and structured visuals to HTML slide objects."""
    source = list(getattr(outline, "slides", []) or [])
    count = int(getattr(outline, "slide_count", 0) or len(source))
    if not 10 <= count <= 25 or len(source) != count:
        raise ValueError("Taqdimot 10–25 slayd oralig‘ida va to‘liq bo‘lishi kerak.")
    topic = str(getattr(outline, "topic", "Tez Slayd")).strip() or "Tez Slayd"
    result = []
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
        visual_fields = {
            "intent": visual_type,
            "rows": rows if isinstance(rows, list) else [],
            "comparison_sides": sides if isinstance(sides, list) else [],
            "steps": steps if isinstance(steps, list) else [],
            "values": values if isinstance(values, list) else [],
            "quote": str(getattr(item, "quote", "") or ""),
            "attribution": str(getattr(item, "attribution", "") or ""),
            "image_alt": str(getattr(item, "image_alt", "") or ""),
        }
        if index == 0:
            result.append({
                "role": "title", "title": title or topic,
                "subtitle": str(getattr(item, "subtitle", "") or topic),
                "bullets": [],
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
            })
        else:
            if not title or not clean_bullets:
                raise ValueError(f"{index + 1}-slaydda sarlavha yoki mazmun yetishmayapti.")
            role = visual_type if visual_type in {"table", "chart", "image"} else "content"
            result.append({
                "role": role, "title": title, "bullets": clean_bullets,
                **visual_fields,
            })
    return result


def _css_assets() -> tuple[str, str]:
    theme_path = ROOT / "New dizayn" / "src" / "static" / "css" / "slide-themes.css"
    renderer_path = ROOT / "New dizayn" / "src" / "static" / "css" / "slide-renderer.css"
    if not theme_path.is_file() or not renderer_path.is_file():
        raise RuntimeError("HTML/CSS slayd dizayn fayllari topilmadi.")
    return (
        theme_path.read_text(encoding="utf-8"),
        renderer_path.read_text(encoding="utf-8"),
    )


def _build_pptx(slide_images: list[bytes], topic: str, theme: str) -> bytes:
    presentation = Presentation()
    presentation.slide_width = Inches(SLIDE_WIDTH_IN)
    presentation.slide_height = Inches(SLIDE_HEIGHT_IN)
    presentation.core_properties.title = topic[:250]
    presentation.core_properties.subject = f"Tez Slayd • {theme}"
    presentation.core_properties.author = "Tez Slayd"
    blank = presentation.slide_layouts[6]
    for image in slide_images:
        slide = presentation.slides.add_slide(blank)
        slide.shapes.add_picture(
            io.BytesIO(image), 0, 0,
            width=presentation.slide_width, height=presentation.slide_height,
        )
    buffer = io.BytesIO()
    presentation.save(buffer)
    result = buffer.getvalue()
    with zipfile.ZipFile(io.BytesIO(result)) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("PPTX arxivi buzilgan.")
        slide_xml = [
            name for name in archive.namelist()
            if name.startswith("ppt/slides/slide") and name.endswith(".xml")
        ]
        if len(slide_xml) != len(slide_images):
            raise RuntimeError("PPTX slaydlar soni tekshiruvdan o‘tmadi.")
    return result


def _chromium_executable() -> str | None:
    """Prefer an explicitly configured or host-provided Chromium binary."""
    configured = os.getenv("PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH")
    if configured:
        return configured
    for candidate in (
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
        "/usr/bin/chrome",
    ):
        path = Path(candidate)
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    return None


async def export_deck(outline: Any, theme: str) -> ExportedDeck:
    """Render once in Chromium; derive both PDF and image-based PPTX from that DOM."""
    if theme not in THEMES:
        raise ValueError(f"Noma’lum dizayn: {theme}")
    slides = outline_to_render_slides(outline)
    topic = str(getattr(outline, "topic", "Tez Slayd"))
    html = render_deck_html(slides, theme=theme, title=topic)
    html = html.replace(
        '<link rel="stylesheet" href="/miniapp/static/css/slide-themes.css">', ""
    ).replace(
        '<link rel="stylesheet" href="/miniapp/static/css/slide-renderer.css">', ""
    )
    theme_css, renderer_css = _css_assets()

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            headless=True,
            executable_path=_chromium_executable(),
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        try:
            page = await browser.new_page(
                viewport={"width": 1600, "height": 1000},
                device_scale_factor=1,
            )
            await page.set_content(html, wait_until="domcontentloaded")
            await page.add_style_tag(content=theme_css)
            await page.add_style_tag(content=renderer_css)
            await page.evaluate("document.fonts.ready")
            locator = page.locator("article.slide")
            if await locator.count() != len(slides):
                raise RuntimeError("HTML render slaydlar sonini noto‘g‘ri chiqardi.")
            images = []
            for index in range(len(slides)):
                image = await locator.nth(index).screenshot(
                    type="png", animations="disabled", timeout=30_000
                )
                images.append(image)
            pdf = await page.pdf(
                prefer_css_page_size=True,
                print_background=True,
                display_header_footer=False,
                margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
            )
        finally:
            await browser.close()

    pptx = _build_pptx(images, topic, theme)
    if not pdf.startswith(b"%PDF-"):
        raise RuntimeError("PDF fayl imzosi noto‘g‘ri.")
    pdf_pages = len(PdfReader(io.BytesIO(pdf)).pages)
    if pdf_pages != len(slides):
        raise RuntimeError(
            f"PDF sahifalar soni mos emas: {pdf_pages}/{len(slides)}."
        )
    return ExportedDeck(pptx=pptx, pdf=pdf, slide_count=len(slides), theme=theme)
