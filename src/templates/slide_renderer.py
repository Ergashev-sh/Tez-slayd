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
    if not isinstance(role, str) or role not in ROLES:
        role = "content"
    title = _safe_text(slide.get("title", ""))
    subtitle = _safe_text(slide.get("subtitle", ""))
    body = _safe_text(slide.get("body", ""))
    eyebrow = _safe_text(slide.get("eyebrow", f"TEZ SLAYD · {number:02d}"))
    content = f'<p class="slide-body">{body}</p>' if body else ""
    bullets = slide.get("bullets", slide.get("content", []))
    rows = slide.get("rows", [])
    sides = slide.get("comparison_sides", [])
    steps = slide.get("steps", slide.get("events", []))
    quote = str(slide.get("quote") or "").strip()
    attribution = str(slide.get("attribution") or "").strip()

    if role in {"agenda", "references"}:
        content += _render_bullets(bullets)
    elif role == "table" or (isinstance(rows, list) and rows):
        if isinstance(rows, list) and rows:
            content += '<div class="table-wrap"><table>' + "".join(
                "<tr>" + "".join(f"<td>{_safe_text(cell)}</td>" for cell in row[:6])
                + "</tr>" for row in rows[:12] if isinstance(row, (list, tuple))
            ) + "</table></div>"
    elif role == "image":
        image_url = str(slide.get("image_url") or "").strip()
        alt = _safe_text(slide.get("image_alt", "Illustration"))
        if image_url.startswith(("https://", "http://")):
            content += f'<figure class="slide-image"><img src="{_safe_text(image_url)}" alt="{alt}" loading="lazy"></figure>'
        else:
            content += f'<div class="image-placeholder" role="img" aria-label="{alt}">IMAGE / VISUAL</div>'
    elif isinstance(sides, list) and len(sides) == 2:
        content += '<div class="comparison-grid">' + "".join(
            '<section class="comparison-side"><h2>' + _safe_text(side.get("title", ""))
            + '</h2><p>' + _safe_text(side.get("body", side.get("text", "")))
            + '</p>' + _render_bullets(side.get("bullets", [])) + '</section>'
            if isinstance(side, dict) else
            '<section class="comparison-side"><p>' + _safe_text(side) + '</p></section>'
            for side in sides
        ) + '</div>'
    elif isinstance(steps, list) and len(steps) >= 2:
        content += _render_bullets(steps, ordered=True, css_class="sequence-list")
    elif quote and attribution:
        content += f'<blockquote class="slide-quote"><p>{_safe_text(quote)}</p><cite>{_safe_text(attribution)}</cite></blockquote>'
    elif role == "chart" or slide.get("intent") == "chart":
        chart_data = _chart_numbers(slide.get("values"))
        if chart_data:
            max_value = max(abs(value) for value, _ in chart_data) or 1
            bars = "".join(
                f'<div class="chart-item"><span class="chart-value">{_safe_text(label)}</span>'
                f'<span class="chart-bar" style="--bar:{max(4, min(100, abs(value) / max_value * 100)):.1f}%"></span></div>'
                for value, label in chart_data
            )
            content += f'<div class="chart-bars" role="img" aria-label="Raqamli diagramma">{bars}</div>'
        else:
            content += _render_bullets(bullets)
    else:
        content += _render_bullets(bullets)
    if role == "thanks" and not title:
        title = "E’tiboringiz uchun rahmat"
    if role == "title" and not subtitle:
        subtitle = "Ilmiy taqdimot"
    subtitle_html = f'<p class="slide-subtitle">{subtitle}</p>' if subtitle else ""
    layout = layout if isinstance(layout, dict) else {}
    archetypes = {"title", "agenda", "introduction", "single_focus", "two_column",
                  "comparison", "process", "timeline", "data_table", "chart",
                  "visual_story", "quote", "conclusion", "references", "thanks"}
    raw_archetype = layout.get("selected_archetype", "")
    archetype = _safe_text(raw_archetype if isinstance(raw_archetype, str) and raw_archetype in archetypes else "")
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
    clean = []
    semantic_slides = []
    role_aliases = {"plan": "agenda", "intro": "introduction"}
    for raw_item in slides:
        item = dict(raw_item) if isinstance(raw_item, dict) else {}
        raw_role = str(item.get("role") or item.get("kind") or "content")
        item["role"] = role_aliases.get(raw_role, raw_role)
        clean.append(item)
        semantic_slides.append(dict(item))
    generated_plan = build_layout_plan(semantic_slides, {"renderer": "builtin_html"})
    raw_plans = layout_plan.get("plans", []) if isinstance(layout_plan, dict) else []
    plan_numbers = [
        plan.get("output_slide") for plan in raw_plans if isinstance(plan, dict)
    ]
    if (len(raw_plans) != len(clean)
            or len(plan_numbers) != len(clean)
            or any(not isinstance(number, int) or isinstance(number, bool) for number in plan_numbers)
            or set(plan_numbers) != set(range(1, len(clean) + 1))):
        raw_plans = generated_plan["plans"]
    plans_by_slide = {
        plan.get("output_slide"): plan
        for plan in raw_plans
        if isinstance(plan.get("output_slide"), int)
        and 1 <= plan.get("output_slide") <= len(clean)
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
