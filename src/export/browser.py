"""Canonical semantic slide export to a fully editable native PowerPoint deck."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.export.pptx_native import build_editable_pptx
from src.templates.slide_renderer import THEMES, render_deck_html


@dataclass(frozen=True)
class ExportedDeck:
    pptx: bytes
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



async def export_deck(outline: Any, theme: str) -> ExportedDeck:
    """Validate the canonical HTML slide model and create editable PPTX elements."""
    if theme not in THEMES:
        raise ValueError(f"Noma’lum dizayn: {theme}")
    slides = outline_to_render_slides(outline)
    topic = str(getattr(outline, "topic", "Tez Slayd"))
    html = render_deck_html(slides, theme=theme, title=topic)
    if html.count('<article class="slide ') != len(slides):
        raise RuntimeError("HTML render slaydlar sonini noto'g'ri chiqardi.")

    pptx = build_editable_pptx(slides, theme, topic)
    return ExportedDeck(pptx=pptx, slide_count=len(slides), theme=theme)
