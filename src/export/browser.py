"""Canonical semantic slide export to a fully editable native PowerPoint deck."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.export.pptx_native import export_outline, outline_to_native_slides
from src.templates.slide_renderer import THEMES, render_deck_html


@dataclass(frozen=True)
class ExportedDeck:
    pptx: bytes
    slide_count: int
    theme: str
    quality_report: dict | None = None


def outline_to_render_slides(outline: Any, theme: str = "academic-blue") -> list[dict]:
    """Backward-compatible name for the normalized, catalog-resolved export payload."""
    return outline_to_native_slides(outline, theme=theme)


async def export_deck(outline: Any, theme: str) -> ExportedDeck:
    """Validate the canonical HTML slide model and create editable PPTX elements."""
    if theme not in THEMES:
        raise ValueError(f"Noma’lum dizayn: {theme}")
    slides = outline_to_render_slides(outline, theme=theme)
    topic = str(getattr(outline, "topic", "Tez Slayd"))
    html = render_deck_html(slides, theme=theme, title=topic)
    if html.count('<article class="slide ') != len(slides):
        raise RuntimeError("HTML render slaydlar sonini noto'g'ri chiqardi.")

    native_deck = await export_outline(outline, theme)
    return ExportedDeck(
        pptx=native_deck.pptx,
        slide_count=native_deck.slide_count,
        theme=native_deck.theme,
        quality_report=native_deck.quality_report,
    )
