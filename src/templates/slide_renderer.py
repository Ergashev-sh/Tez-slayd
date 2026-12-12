"""HTML/CSS slide template renderer for Tez Slayd.

The built-in HTML renderer consumes the same semantic layout contract as the
uploaded-PPTX pipeline. It does not alter user-provided design assets.
"""
from __future__ import annotations

import logging
from html import escape
from typing import Any

from universal_layout_engine import build_layout_plan
from src.templates import builtin, catalog

MAX_SLIDES = 25
THEMES = {
    "academic-blue": "Akademik Ko‘k",
    "business-pro": "Biznes Pro",
    "minimalist-light": "Minimalist",
    "tech-cyan": "Texnologiya",
    "emerald-edu": "Ekologiya va Tabiat",
    "royal-indigo": "Strategiya Indigo",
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


def _render_layout_component(slide: dict, number: int) -> str:
    """Render one of the Stage 3 Gamma layout components inside a 16:9 slide."""
    layout_type = str(slide.get("layout_type") or "").strip()
    if layout_type not in {
        "cover", "split_image", "bento_3", "bento_4",
        "timeline_steps", "big_stats", "comparison", "chart_insight",
    }:
        return ""

    reroll = (
        '<button type="button" class="slide-layout-reroll" '
        f'data-layout-reroll="{_safe_text(layout_type)}">'
        'Layoutni o‘zgartirish</button>'
    )
    title = _safe_text(slide.get("title", ""))

    if layout_type == "cover":
        subtitle = _safe_text(slide.get("subtitle", slide.get("body", "")))
        tag = _safe_text(slide.get("tag", ""))
        body = (
            '<section class="gamma-layout gamma-cover" data-layout-type="cover">'
            '<div class="gamma-card gamma-cover-copy">'
            f'<p class="gamma-tag">{tag}</p>'
            f'<h1 contenteditable="true" data-edit-field="title">{title}</h1>'
            f'<p contenteditable="true" data-edit-field="subtitle">{subtitle}</p>'
            '</div></section>'
        )
    elif layout_type == "split_image":
        copy = _safe_text(slide.get("body", ""))
        highlights = slide.get("highlights", [])
        highlights_html = "".join(
            f"<li contenteditable=\"true\" data-edit-field=\"highlights\">{_safe_text(item)}</li>"
            for item in highlights[:3]
        ) if isinstance(highlights, list) else ""
        body = (
            '<section class="gamma-layout gamma-split-image" data-layout-type="split_image">'
            '<div class="gamma-card gamma-copy">'
            f'<h1 contenteditable="true" data-edit-field="title">{title}</h1>'
            f'<p contenteditable="true" data-edit-field="body">{copy}</p>'
            f'<ul>{highlights_html}</ul>'
            '</div><figure class="gamma-card gamma-media">'
            '<span>16:9 vizual</span></figure></section>'
        )
    elif layout_type in {"bento_3", "bento_4"}:
        cards = slide.get("cards", [])
        card_count = 3 if layout_type == "bento_3" else 4
        cards_html = ""
        for index, card in enumerate(cards[:card_count], 1):
            if not isinstance(card, dict):
                continue
            card_title = _safe_text(card.get("card_title", ""))
            card_text = _safe_text(card.get("card_text", ""))
            icon = _safe_text(card.get("icon", "◆"))[:50]
            cards_html += (
                '<article class="gamma-bento-card">'
                f'<div class="gamma-card-icon" aria-label="{icon}">{icon[:2]}</div>'
                f'<h2 contenteditable="true" data-edit-field="card_title" '
                f'data-card="{index}">{card_title}</h2>'
                f'<p contenteditable="true" data-edit-field="card_text" '
                f'data-card="{index}">{card_text}</p></article>'
            )
        body = (
            f'<section class="gamma-layout gamma-bento {layout_type.replace("_", "-")}" '
            f'data-layout-type="{layout_type}">'
            f'<h1 contenteditable="true" data-edit-field="title">{title}</h1>'
            f'<div class="gamma-bento-grid">{cards_html}</div></section>'
        )
    elif layout_type == "timeline_steps":
        steps = slide.get("steps", [])
        steps_html = "".join(
            '<li class="gamma-timeline-step">'
            f'<span class="gamma-step-num">{_safe_text(step.get("step_num", ""))}</span>'
            f'<h2 contenteditable="true" data-edit-field="step_title" '
            f'data-step="{index}">{_safe_text(step.get("step_title", ""))}</h2>'
            f'<p contenteditable="true" data-edit-field="step_desc" '
            f'data-step="{index}">{_safe_text(step.get("step_desc", ""))}</p></li>'
            for index, step in enumerate(steps[:4], 1)
            if isinstance(step, dict)
        )
        body = (
            '<section class="gamma-layout gamma-timeline" data-layout-type="timeline_steps">'
            f'<h1 contenteditable="true" data-edit-field="title">{title}</h1>'
            f'<ol class="gamma-timeline-list">{steps_html}</ol></section>'
        )
    elif layout_type == "big_stats":
        metrics = slide.get("metrics", [])
        metrics_html = "".join(
            '<article class="gamma-metric">'
            f'<strong class="gamma-metric-value" contenteditable="true" '
            f'data-edit-field="value" data-metric="{index}">{_safe_text(metric.get("value", ""))}</strong>'
            f'<h2 contenteditable="true" data-edit-field="label" '
            f'data-metric="{index}">{_safe_text(metric.get("label", ""))}</h2>'
            f'<p contenteditable="true" data-edit-field="subtext" '
            f'data-metric="{index}">{_safe_text(metric.get("subtext", ""))}</p></article>'
            for index, metric in enumerate(metrics[:3], 1)
            if isinstance(metric, dict)
        )
        body = (
            '<section class="gamma-layout gamma-big-stats" data-layout-type="big_stats">'
            f'<h1 contenteditable="true" data-edit-field="title">{title}</h1>'
            f'<div class="gamma-metrics-grid">{metrics_html}</div></section>'
        )
    elif layout_type == "comparison":
        sides_html = ""
        for side_name, side_title in (("left_col", "Left"), ("right_col", "Right")):
            side = slide.get(side_name, {})
            if not isinstance(side, dict):
                side = {}
            header = _safe_text(side.get("header", side_title))
            points = side.get("points", [])
            points_html = "".join(
                f'<li contenteditable="true" data-edit-field="points" '
                f'data-side="{side_name}" data-point="{index}">{_safe_text(point)}</li>'
                for index, point in enumerate(points[:4], 1)
                if isinstance(point, str)
            )
            sides_html += (
                '<article class="gamma-comparison-side">'
                f'<h2 contenteditable="true" data-edit-field="header" '
                f'data-side="{side_name}">{header}</h2><ul>{points_html}</ul></article>'
            )
        body = (
            '<section class="gamma-layout gamma-comparison" data-layout-type="comparison">'
            f'<h1 contenteditable="true" data-edit-field="title">{title}</h1>'
            f'<div class="gamma-comparison-grid">{sides_html}</div></section>'
        )
    else:
        labels = slide.get("labels", [])
        values = slide.get("values", [])
        bars = ""
        maximum = max((abs(float(value)) for value in values if isinstance(value, (int, float))), default=1) or 1
        for label, value in zip(labels[:5], values[:5]):
            if not isinstance(value, (int, float)):
                continue
            height = max(8, min(100, abs(float(value)) / maximum * 100))
            bars += (
                f'<span class="gamma-chart-bar" style="height:{height:.1f}%" '
                f'title="{_safe_text(label)}"></span>'
            )
        insight = _safe_text(slide.get("insight_text", ""))
        body = (
            '<section class="gamma-layout gamma-chart" data-layout-type="chart_insight">'
            '<div class="gamma-card gamma-chart-copy">'
            f'<h1 contenteditable="true" data-edit-field="title">{title}</h1>'
            f'<p contenteditable="true" data-edit-field="insight_text">{insight}</p>'
            f'</div><div class="gamma-chart-bars" role="img">{bars}</div></section>'
        )

    return reroll + body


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

    layout_component = _render_layout_component(slide, number)
    if layout_component:
        content = layout_component
    elif role in {"agenda", "references"}:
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
            visual_caption = _safe_text(slide.get("image_alt") or "Mavzuga mos vizual sxema")
            content += (
                f'<figure class="image-placeholder" role="img" aria-label="{alt}">'
                '<svg viewBox="0 0 640 330" aria-hidden="true" focusable="false">'
                '<defs><linearGradient id="visualGradient" x1="0" y1="0" x2="1" y2="1">'
                '<stop offset="0" stop-color="#2563eb"/><stop offset="1" stop-color="#0f766e"/>'
                '</linearGradient></defs>'
                '<rect x="0" y="0" width="640" height="330" rx="24" fill="url(#visualGradient)"/>'
                '<circle cx="510" cy="74" r="92" fill="#ffffff" opacity=".14"/>'
                '<circle cx="112" cy="282" r="126" fill="#ffffff" opacity=".10"/>'
                '<rect x="82" y="72" width="212" height="172" rx="18" fill="#ffffff" opacity=".94"/>'
                '<rect x="112" y="105" width="150" height="14" rx="7" fill="#2563eb" opacity=".8"/>'
                '<rect x="112" y="137" width="118" height="10" rx="5" fill="#94a3b8"/>'
                '<rect x="112" y="160" width="138" height="10" rx="5" fill="#cbd5e1"/>'
                '<rect x="112" y="194" width="54" height="28" rx="8" fill="#0f766e" opacity=".9"/>'
                '<rect x="322" y="128" width="224" height="116" rx="18" fill="#ffffff" opacity=".18" stroke="#ffffff" stroke-width="3"/>'
                '<path d="M350 212 L398 178 L438 194 L500 150" fill="none" stroke="#ffffff" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>'
                '<circle cx="350" cy="212" r="8" fill="#ffffff"/><circle cx="398" cy="178" r="8" fill="#ffffff"/>'
                '<circle cx="438" cy="194" r="8" fill="#ffffff"/><circle cx="500" cy="150" r="8" fill="#ffffff"/>'
                '</svg>'
                f'<figcaption>{visual_caption}</figcaption></figure>'
            )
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

    layout_type = str(slide.get("layout_type") or "").strip()
    layout_type_attr = (
        f' data-layout-type="{_safe_text(layout_type)}"' if layout_type else ""
    )
    if layout_component:
        return (
            f'<article class="slide theme-{theme} role-{role}" data-slide="{number}"'
            f'{layout_type_attr}>'
            f'<div class="slide-main gamma-slide-main">{layout_component}</div>'
            f'<div class="slide-footer"><span>TEZ SLAYD</span>'
            f'<span>{number:02d} / {{total}}</span></div></article>'
        )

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
    layout_id = layout.get("layout_id")
    layout_id_attr = (
        f' data-layout-id="{_safe_text(layout_id)}"'
        if isinstance(layout_id, str) and layout_id else ""
    )
    overflow_attr = ' data-layout-overflow="true"' if layout.get("layout_overflow") else ""
    regions = layout.get("regions")
    region_ids = [
        region.get("region_id") for region in regions
        if isinstance(region, dict) and isinstance(region.get("region_id"), str)
    ] if isinstance(regions, list) else []
    regions_attr = (
        f' data-layout-regions="{_safe_text(",".join(region_ids))}"'
        if region_ids else ""
    )
    capacity = layout.get("capacity")
    max_words = capacity.get("max_total_words") if isinstance(capacity, dict) else None
    capacity_attr = (
        f' data-layout-capacity-words="{max_words}"'
        if isinstance(max_words, int) and not isinstance(max_words, bool) else ""
    )
    return (
        f'<article class="slide theme-{theme} role-{role}" data-slide="{number}"'
        f'{layout_attr}{layout_id_attr}{regions_attr}{capacity_attr}{overflow_attr}{source_attr}>'
        f'<div class="slide-top"><span>{eyebrow}</span><span>{number:02d}</span></div>'
        f'<div class="slide-main"><div class="slide-copy"><h1>{title}</h1>'
        f'{subtitle_html}{content}</div></div>'
        f'<div class="slide-footer"><span>TEZ SLAYD</span>'
        f'<span>{number:02d} / {{total}}</span></div></article>'
    )


SAMPLE_PREVIEW_SLIDES: list[dict] = [
    {"role": "title", "title": "Namuna taqdimot", "subtitle": "Dizayn ko'rinishi"},
    {"role": "agenda", "title": "Reja", "bullets": ["Kirish", "Asosiy qism", "Xulosa"]},
    {"role": "introduction", "title": "Kirish", "body": "Mavzuning qisqacha tavsifi va maqsadi."},
    {"role": "content", "title": "Taqqoslash",
     "comparison_sides": [{"title": "A varianti", "body": "Birinchi yondashuv"},
                           {"title": "B varianti", "body": "Ikkinchi yondashuv"}]},
    {"role": "content", "title": "Jarayon bosqichlari",
     "steps": ["Tahlil", "Loyihalash", "Amalga oshirish", "Tekshirish"]},
    {"role": "image", "title": "Vizual izoh", "image_alt": "Mavzuga mos sxema"},
    {"role": "chart", "title": "Raqamlar",
     "values": [{"label": "2023", "value": 10}, {"label": "2024", "value": 18},
                {"label": "2025", "value": 27}]},
    {"role": "table", "title": "Ma'lumotlar jadvali",
     "rows": [["Ko'rsatkich", "Qiymat"], ["Birinchi", "12"], ["Ikkinchi", "27"]]},
    {"role": "conclusion", "title": "Xulosa", "body": "Asosiy natijalar va tavsiyalar."},
    {"role": "references", "title": "Manbalar", "bullets": ["Manba 1", "Manba 2"]},
]


def render_preview_html(theme: str) -> str:
    """Render the same canonical sample deck through the production renderer.

    Used so a catalog/admin preview is never a hand-maintained mockup: it is
    pixel-for-pixel the HTML the real export pipeline would produce for this
    theme (doc 3-bosqich: "Preview asset'lari final renderer'dan olinadi").
    """
    return render_deck_html(SAMPLE_PREVIEW_SLIDES, theme=theme, title="Namuna taqdimot")


def render_deck_html(
    slides: list[dict],
    theme: str = "academic-blue",
    title: str = "Tez Slayd",
    layout_plan: dict | None = None,
    layout_catalog: list[dict] | None = None,
) -> str:
    """Render up to 25 slides using the shared semantic layout plan."""
    if not isinstance(slides, list) or not 10 <= len(slides) <= MAX_SLIDES:
        raise ValueError("Taqdimot 10 tadan 25 tagacha slayd bo‘lishi kerak.")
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

    compatibility_catalog = (
        layout_catalog if isinstance(layout_catalog, list)
        else builtin.build_manifest(theme)["layout_catalog"]
    )
    resolved_layouts = catalog.resolve_layout_compatibility(
        {"layout_catalog": compatibility_catalog}, raw_plans
    )
    for plan, resolved in zip(raw_plans, resolved_layouts):
        plan["layout_id"] = resolved["layout_id"]
        plan["regions"] = resolved["regions"]
        plan["capacity"] = resolved["capacity"]
        plan["layout_overflow"] = resolved["overflow"]
        if resolved["overflow"]:
            logging.getLogger("tez-slayd.layout").warning(
                "Slide %s exceeds template word capacity: %s/%s",
                plan.get("output_slide"),
                resolved["word_count"],
                resolved["capacity"].get("max_total_words"),
            )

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
        '<link rel="stylesheet" href="/miniapp/static/css/slide-themes.css">'
        '<link rel="stylesheet" href="/miniapp/static/css/themes.css">'
        '<link rel="stylesheet" href="/miniapp/static/css/layout-components.css">'
        '<link rel="stylesheet" href="/miniapp/static/css/slide-renderer.css">'
        '</head><body><main class="deck">' + articles + '</main></body></html>'
    )
