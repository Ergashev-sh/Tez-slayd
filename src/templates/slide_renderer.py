"""HTML/CSS slide template renderer for Tez Slayd.

Dependency-free renderer for safe 16:9 HTML slides. Supports up to 25 slides
in the unified Maximalism visual style. PPTX export remains a separate pipeline.
"""
from __future__ import annotations

from html import escape
from typing import Any

MAX_SLIDES = 25
THEMES = {
    "minimal": "Minimal Pop",
    "professional": "Bold Business",
    "modern": "Neo Modern",
    "corporate": "Corporate Pop",
    "gradient": "Color Burst",
    "dark": "Night Contrast",
    "academic": "Academic Editorial",
    "creative": "Creative Burst",
    "editorial": "Editorial Cut",
    "swiss": "Swiss Grid",
    "glass": "Glass Layers",
    "nature": "Eco Forms",
    "luxury": "Luxury Signal",
    "tech": "Tech Matrix",
    "warm": "Warm Geometry",
}
ROLES = {"title", "agenda", "introduction", "content", "image", "table",
         "chart", "conclusion", "references", "thanks"}


def _safe_text(value: Any) -> str:
    return escape(str(value if value is not None else ""), quote=True)


def _render_bullets(items: Any) -> str:
    if not isinstance(items, (list, tuple)):
        return ""
    return "<ul>" + "".join(f"<li>{_safe_text(item)}</li>" for item in items[:8]) + "</ul>"


def _render_slide(slide: dict, number: int, theme: str, layout: dict | None = None) -> str:
    role = slide.get("role", "content")
    if role not in ROLES:
        role = "content"
    title = _safe_text(slide.get("title", ""))
    subtitle = _safe_text(slide.get("subtitle", ""))
    body = _safe_text(slide.get("body", ""))
    eyebrow = _safe_text(slide.get("eyebrow", f"TEZ SLAYD · {number:02d}"))
    content = f'<p class="slide-body">{body}</p>' if body else ""
    if role in {"agenda", "references"}:
        content += _render_bullets(slide.get("bullets"))
    elif role == "table":
        rows = slide.get("rows", [])
        if isinstance(rows, list) and rows:
            content += '<div class="table-wrap"><table>' + "".join(
                "<tr>" + "".join(f"<td>{_safe_text(cell)}</td>" for cell in row[:5])
                + "</tr>" for row in rows[:10] if isinstance(row, (list, tuple))
            ) + "</table></div>"
    elif role == "image":
        alt = _safe_text(slide.get("image_alt", "Illustration"))
        content += f'<div class="image-placeholder" role="img" aria-label="{alt}">IMAGE / VISUAL</div>'
    elif role == "chart":
        values = slide.get("values", [])
        if isinstance(values, list) and values:
            bars = []
            for value in values[:8]:
                try:
                    height = max(4, min(100, int(value)))
                except (TypeError, ValueError, OverflowError):
                    height = 30
                bars.append(f'<span style="--bar:{height}%"></span>')
            content += '<div class="chart-bars">' + "".join(bars) + '</div>'
    else:
        content += _render_bullets(slide.get("bullets"))
    if role == "thanks" and not title:
        title = "E’tiboringiz uchun rahmat"
    if role == "title" and not subtitle:
        subtitle = "Ilmiy taqdimot"
    subtitle_html = f'<p class="slide-subtitle">{subtitle}</p>' if subtitle else ""
    layout = layout if isinstance(layout, dict) else {}
    archetype = _safe_text(layout.get("selected_archetype", ""))
    source_slide = layout.get("source_template_slide")
    source_attr = f' data-template-slide="{int(source_slide)}"' if isinstance(source_slide, int) and not isinstance(source_slide, bool) and source_slide > 0 else ""
    layout_attr = f' data-layout="{archetype}"' if archetype else ""
    return (
        f'<article class="slide theme-{theme} role-{role}" data-slide="{number}"{layout_attr}{source_attr}>'
        f'<div class="slide-top"><span>{eyebrow}</span><span>{number:02d}</span></div>'
        f'<div class="slide-main"><div class="slide-copy"><h1>{title}</h1>'
        f'{subtitle_html}{content}</div></div>'
        f'<div class="slide-footer"><span>TEZ SLAYD</span>'
        f'<span>{number:02d} / {{total}}</span></div></article>'
    )


def render_deck_html(
    slides: list[dict],
    theme: str = "academic",
    title: str = "Tez Slayd",
    layout_plan: dict | None = None,
) -> str:
    """Render slides and optionally consume the renderer-neutral layout plan."""
    if not isinstance(slides, list) or not 1 <= len(slides) <= MAX_SLIDES:
        raise ValueError("Taqdimot 1 tadan 25 tagacha slayd bo‘lishi kerak.")
    if theme not in THEMES:
        raise ValueError(f"Noma’lum dizayn: {theme}")
    clean = [item if isinstance(item, dict) else {} for item in slides]
    raw_plans = layout_plan.get("plans", []) if isinstance(layout_plan, dict) else []
    plans_by_slide = {
        plan.get("output_slide"): plan
        for plan in raw_plans
        if isinstance(plan, dict) and isinstance(plan.get("output_slide"), int)
    }
    articles = "".join(
        _render_slide(item, i, theme, plans_by_slide.get(i))
        for i, item in enumerate(clean, 1)
    )
    articles = articles.replace("{total}", str(len(clean)))
    return (
        '<!doctype html><html lang="uz"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{_safe_text(title)}</title>'
        '<link rel="stylesheet" href="/static/css/pptx-themes.css">'
        '</head><body><main class="deck">' + articles + '</main></body></html>'
    )
