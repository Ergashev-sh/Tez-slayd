"""HTML/CSS slide template renderer for Tez Slayd.

The built-in HTML renderer consumes the same semantic layout contract as the
uploaded-PPTX pipeline. It does not alter user-provided design assets.
"""
from __future__ import annotations

from html import escape
from typing import Any

from universal_layout_engine import build_layout_plan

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
ARCHETYPES = {
    "title", "agenda", "introduction", "single_focus", "two_column",
    "comparison", "process", "timeline", "data_table", "chart",
    "visual_story", "quote", "conclusion", "references", "thanks",
}


def _safe_text(value: Any) -> str:
    return escape(str(value if value is not None else ""), quote=True)


def _render_bullets(items: Any, ordered: bool = False, css_class: str = "") -> str:
    if not isinstance(items, (list, tuple)):
        return ""
    tag = "ol" if ordered else "ul"
    class_attr = f' class="{_safe_text(css_class)}"' if css_class else ""
    return f"<{tag}{class_attr}>" + "".join(
        f"<li>{_safe_text(item)}</li>" for item in items[:10]
    ) + f"</{tag}>"


def _chart_numbers(values: Any) -> list[tuple[float, str]]:
    if not isinstance(values, list) or len(values) < 2:
        return []
    units = set()
    missing_units = 0
    result = []
    for item in values[:10]:
        if isinstance(item, dict):
            raw, unit = item.get("value"), item.get("unit")
            if unit is not None:
                units.add(str(unit).strip().casefold())
            else:
                missing_units += 1
            label = item.get("label", raw)
        else:
            raw, label = item, item
            missing_units += 1
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            return []
        number = float(raw)
        if not (-float("inf") < number < float("inf")):
            return []
        result.append((number, str(label)))
    if len(units) > 1 or (units and missing_units):
        return []
    return result


def _valid_table_rows(rows: Any) -> bool:
    if not isinstance(rows, list) or len(rows) < 2:
        return False
    if not all(isinstance(row, (list, tuple)) for row in rows):
        return False
    columns = len(rows[0])
    return columns >= 2 and all(
        len(row) == columns and any(str(cell).strip() for cell in row if cell is not None)
        for row in rows
    )


def _valid_comparison_sides(sides: Any) -> bool:
    if not isinstance(sides, list) or len(sides) != 2:
        return False
    for side in sides:
        if isinstance(side, dict):
            if not any(str(side.get(key) or "").strip() for key in ("title", "body", "text")):
                return False
        elif not str(side).strip():
            return False
    return True


def _valid_sequence(items: Any) -> bool:
    if not isinstance(items, list) or len(items) < 2:
        return False
    for item in items:
        if isinstance(item, dict):
            if not any(str(item.get(key) or "").strip() for key in ("date", "year", "title", "label", "body", "text")):
                return False
        elif not str(item).strip():
            return False
    return True


def _render_sequence(items: Any) -> str:
    if not isinstance(items, (list, tuple)):
        return ""
    rendered = []
    for item in items[:10]:
        if isinstance(item, dict):
            date = item.get("date", item.get("year", ""))
            title = item.get("title", item.get("label", ""))
            body = item.get("body", item.get("text", ""))
            label = " ".join(str(value).strip() for value in (date, title, body) if value)
        else:
            label = str(item)
        rendered.append(label)
    return _render_bullets(rendered, ordered=True, css_class="sequence-list")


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
    steps = slide.get("steps", slide.get("events", slide.get("dates", [])))
    quote = str(slide.get("quote") or "").strip()
    attribution = str(slide.get("attribution") or "").strip()

    if role in {"agenda", "references"}:
        content += _render_bullets(bullets)
    elif role == "table" or (isinstance(rows, list) and rows):
        if _valid_table_rows(rows):
            content += '<div class="table-wrap"><table>' + "".join(
                "<tr>" + "".join(f"<td>{_safe_text(cell)}</td>" for cell in row[:6])
                + "</tr>" for row in rows[:12]
            ) + "</table></div>"
        else:
            content += _render_bullets(bullets)
    elif role == "image" or slide.get("intent") == "visual_story" or slide.get("image_url"):
        image_url = str(slide.get("image_url") or "").strip()
        alt = _safe_text(slide.get("image_alt", "Illustration"))
        if image_url.startswith(("https://", "http://")):
            content += f'<figure class="slide-image"><img src="{_safe_text(image_url)}" alt="{alt}" loading="lazy"></figure>'
        else:
            content += f'<div class="image-placeholder" role="img" aria-label="{alt}">IMAGE / VISUAL</div>'
    elif _valid_comparison_sides(sides):
        content += '<div class="comparison-grid">' + "".join(
            '<section class="comparison-side"><h2>' + _safe_text(side.get("title", ""))
            + '</h2><p>' + _safe_text(side.get("body", side.get("text", "")))
            + '</p>' + _render_bullets(side.get("bullets", [])) + '</section>'
            if isinstance(side, dict) else
            '<section class="comparison-side"><p>' + _safe_text(side) + '</p></section>'
            for side in sides
        ) + '</div>'
    elif _valid_sequence(steps):
        content += _render_sequence(steps)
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
    raw_archetype = layout.get("selected_archetype", "")
    archetype = raw_archetype if isinstance(raw_archetype, str) and raw_archetype in ARCHETYPES else ""
    source_slide = layout.get("source_template_slide")
    source_attr = (
        f' data-template-slide="{int(source_slide)}"'
        if isinstance(source_slide, int) and not isinstance(source_slide, bool) and source_slide > 0
        else ""
    )
    layout_attr = f' data-layout="{_safe_text(archetype)}"' if archetype else ""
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
    """Render up to 25 slides using the shared semantic layout plan."""
    if not isinstance(slides, list) or not 1 <= len(slides) <= MAX_SLIDES:
        raise ValueError("Taqdimot 1 tadan 25 tagacha slayd bo‘lishi kerak.")
    if not isinstance(theme, str) or theme not in THEMES:
        raise ValueError(f"Noma’lum dizayn: {theme}")

    clean = []
    role_aliases = {"plan": "agenda", "intro": "introduction"}
    for raw_item in slides:
        item = dict(raw_item) if isinstance(raw_item, dict) else {}
        raw_role = str(item.get("role") or item.get("kind") or "content")
        item["role"] = role_aliases.get(raw_role, raw_role)
        clean.append(item)

    generated_plan = build_layout_plan(clean, {"renderer": "builtin_html"})
    raw_plans = layout_plan.get("plans", []) if isinstance(layout_plan, dict) else []
    plan_numbers = [
        plan.get("output_slide") for plan in raw_plans if isinstance(plan, dict)
    ]
    if (len(raw_plans) != len(clean)
            or len(plan_numbers) != len(clean)
            or any(not isinstance(number, int) or isinstance(number, bool) for number in plan_numbers)
            or set(plan_numbers) != set(range(1, len(clean) + 1))
            or any(not isinstance(plan.get("selected_archetype"), str)
                   or plan.get("selected_archetype") not in ARCHETYPES
                   for plan in raw_plans)):
        raw_plans = generated_plan["plans"]

    plans_by_slide = {
        plan.get("output_slide"): plan
        for plan in raw_plans
        if isinstance(plan, dict)
        and isinstance(plan.get("output_slide"), int)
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
