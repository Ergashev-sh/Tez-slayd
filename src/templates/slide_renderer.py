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
from design_system.themes import THEMES as DESIGN_THEMES

MAX_SLIDES = 30
THEMES = {
    template_id: metadata["display_name"]
    for template_id, metadata in builtin._THEMES.items()
}
THEMES.update({theme_id: theme.name for theme_id, theme in DESIGN_THEMES.items()})


def _catalog_theme(theme_id: str) -> str:
    return theme_id if theme_id in builtin._THEMES or builtin.is_presenton_template(theme_id) else "minimalist-light"
ROLES = {"title", "agenda", "introduction", "content", "image", "table",
         "chart", "conclusion", "references", "thanks"}
ARCHETYPES = {
    "title", "agenda", "introduction", "single_focus", "two_column",
    "comparison", "process", "timeline", "data_table", "chart",
    "visual_story", "quote", "conclusion", "references", "thanks",
}



def _icon_svg(value: Any) -> str:
    """Render a fixed Lucide-like SVG; model-provided SVG is never trusted."""
    name = str(value or "").strip().casefold().replace(" ", "-")
    paths = {
        "lightbulb": '<path d="M9 18h6M10 22h4M8 14a7 7 0 1 1 8 0c-1 1-1 2-1 3h-6c0-1-1-2-1-3"/>',
        "chart": '<path d="M3 3v18h18M7 14l4-4 4 3 5-7"/>',
        "users": '<path d="M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="10" cy="7" r="4"/>',
        "target": '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
        "shield": '<path d="M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11"/>',
        "globe": '<circle cx="12" cy="12" r="10"/><path d="M2 12h20M12 2a15 15 0 0 1 0 20 15 15 0 0 1 0-20"/>',
        "rocket": '<path d="M4 20c4-1 5-3 5-5M12 15l-3-3c2-4 6-7 12-8-1 6-4 10-8 12z"/>',
    }
    path = paths.get(name, '<path d="M12 3v18M3 12h18"/><circle cx="12" cy="12" r="9"/>')
    return '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + path + '</svg>'


def _safe_text(value: Any) -> str:
    return escape(str(value if value is not None else ""), quote=True)


def _has_image_slot(theme: str, archetype: str) -> bool:
    """Match HTML image placement to the image slots available in the PPTX layout."""
    if not archetype:
        return False
    if not builtin.is_presenton_template(theme):
        return archetype in {"title", "visual_story"}
    try:
        from src.export.presenton_layout_renderer import load_template, select_layout
        template = load_template(theme)
        if not template:
            return False
        layout = select_layout(template, archetype)

        def contains_image(value: Any) -> bool:
            if isinstance(value, dict):
                kind = str(value.get("type") or "").casefold()
                if kind in {"image", "picture"}:
                    return True
                return any(contains_image(child) for child in value.values())
            if isinstance(value, list):
                return any(contains_image(child) for child in value)
            return False

        return contains_image(layout)
    except Exception:
        logging.getLogger("tez-slayd.html-renderer").debug(
            "image_slot_lookup_failed theme=%s archetype=%s", theme, archetype, exc_info=True,
        )
        return False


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


def _render_cards(cards: Any) -> str:
    if not isinstance(cards, (list, tuple)):
        return ""
    clean = []
    for card in cards[:4]:
        if not isinstance(card, dict):
            continue
        icon = _icon_svg(card.get("icon"))
        heading = _safe_text(card.get("heading") or "")
        body = _safe_text(card.get("body") or "")
        metric = _safe_text(card.get("metric_or_badge") or "")
        if not heading or not body:
            continue
        badge = f'<small class="gamma-card-metric">{metric}</small>' if metric else ""
        clean.append(
            '<article class="gamma-card">'
            f'<div class="gamma-card-icon" aria-hidden="true">{icon}</div>'
            f'{badge}<h3>{heading}</h3><p>{body}</p></article>'
        )
    return '<div class="gamma-card-grid">' + "".join(clean) + '</div>' if clean else ""


def _render_big_stats(values: Any) -> str:
    if not isinstance(values, (list, tuple)):
        return ""
    cards = []
    for value in values[:3]:
        if not isinstance(value, dict) or isinstance(value.get("value"), bool):
            continue
        number = value.get("value")
        if not isinstance(number, (int, float)):
            continue
        metric = _safe_text(f"{number:g}{str(value.get('unit') or '')}")
        label = _safe_text(value.get("label") or "")
        cards.append(
            '<article class="gamma-stat-card">'
            f'<strong>{metric}</strong><span>{label}</span></article>'
        )
    return '<div class="gamma-stat-grid">' + "".join(cards) + '</div>' if len(cards) == 3 else ""


def _render_split_image(image_url: str, alt: str, has_slot: bool, cards: Any, bullets: Any) -> str:
    if not has_slot or not image_url.startswith(("https://", "http://", "data:image/jpeg;base64,")):
        return _render_cards(cards) or _render_bullets(bullets)
    visual = f'<figure class="slide-image"><img src="{_safe_text(image_url)}" alt="{alt}" loading="lazy"></figure>'
    if isinstance(cards, list) and cards:
        text_content = []
        for card in cards[:3]:
            if not isinstance(card, dict):
                continue
            heading = _safe_text(card.get("heading") or "")
            body = _safe_text(card.get("body") or "")
            icon = _safe_text(card.get("icon") or "•")
            if heading and body:
                text_content.append(
                    f'<article class="gamma-split-card"><h3>{icon} {heading}</h3><p>{body}</p></article>'
                )
        copy = '<div class="gamma-split-cards">' + "".join(text_content) + '</div>'
    else:
        copy = '<div class="gamma-split-copy">' + _render_bullets(bullets) + '</div>'
    return f'<div class="gamma-split-layout">{visual}{copy}</div>'


def _render_slide(slide: dict, number: int, theme: str, layout: dict | None = None) -> str:
    role = slide.get("role", "content")
    if not isinstance(role, str) or role not in ROLES:
        role = "content"
    archetype = (
        (layout or {}).get("selected_archetype")
        or slide.get("selected_archetype")
        or slide.get("layout_type")
        or ("visual_story" if role == "image" else role)
    )
    has_image_slot = _has_image_slot(_catalog_theme(theme), str(archetype))
    title = _safe_text(slide.get("title", ""))
    subtitle = _safe_text(slide.get("subtitle", ""))
    body = _safe_text(slide.get("body", ""))
    eyebrow = _safe_text(slide.get("eyebrow", f"TEZ SLAYD · {number:02d}"))
    content = f'<p class="slide-body">{body}</p>' if body else ""
    bullets = slide.get("bullets", slide.get("content", []))
    cards = slide.get("cards", [])
    gamma_layout_type = slide.get("gamma_layout_type") or slide.get("layout_type") or ""
    rows = slide.get("rows", [])
    sides = slide.get("comparison_sides", [])
    steps = slide.get("steps", slide.get("events", slide.get("dates", [])))
    quote = str(slide.get("quote") or "").strip()
    attribution = str(slide.get("attribution") or "").strip()

    if role in {"agenda", "references"}:
        content += _render_bullets(bullets)
    elif gamma_layout_type == "big_stats":
        content += _render_big_stats(slide.get("values")) or _render_bullets(bullets)
    elif gamma_layout_type == "split_image_text":
        content += _render_split_image(
            str(slide.get("image_url") or "").strip(),
            _safe_text(slide.get("image_alt") or "Mavzuga mos rasm"),
            has_image_slot, cards, bullets,
        )
    elif role == "table" or (isinstance(rows, list) and rows):
        if _valid_table_rows(rows):
            content += '<div class="table-wrap"><table>' + "".join(
                "<tr>" + "".join(f"<td>{_safe_text(cell)}</td>" for cell in row[:6])
                + "</tr>" for row in rows[:12]
            ) + "</table></div>"
        else:
            content += _render_bullets(bullets)
    elif role == "image" or slide.get("intent") == "visual_story":
        image_url = str(slide.get("image_url") or "").strip()
        alt = _safe_text(slide.get("image_alt") or slide.get("image_query") or "Illustration")
        if has_image_slot and image_url.startswith(("https://", "http://", "data:image/jpeg;base64,")):
            content += f'<figure class="slide-image"><img src="{_safe_text(image_url)}" alt="{alt}" loading="lazy"></figure>'
        else:
            # Optional image failure is non-fatal: keep the slide's actual content,
            # never render an empty grey image frame.
            content += _render_cards(cards) or _render_bullets(bullets)
    elif cards:
        content += _render_cards(cards)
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
    elif quote:
        citation = f'<cite>{_safe_text(attribution)}</cite>' if attribution else ""
        content += f'<blockquote class="slide-quote"><p>{_safe_text(quote)}</p>{citation}</blockquote>'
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

    if has_image_slot and role not in {"image", "title", "thanks"} and slide.get("image_url"):
        image_url = str(slide.get("image_url") or "").strip()
        if image_url.startswith(("https://", "http://", "data:image/jpeg;base64,")):
            content += (
                '<figure class="slide-image slide-image-inline" style="margin:12px 0 0;max-height:170px;overflow:hidden;border-radius:14px;">'
                '<img src="' + _safe_text(image_url) + '" alt="' + _safe_text(slide.get("image_alt") or "Mavzuga mos rasm")
                + '" loading="lazy" style="display:block;width:100%;height:170px;object-fit:cover;"></figure>'
            )

    if role == "thanks" and not title:
        title = "E’tiboringiz uchun rahmat"
    if role == "title" and not subtitle:
        subtitle = "Ilmiy taqdimot"
    subtitle_html = f'<p class="slide-subtitle">{subtitle}</p>' if subtitle else ""

    layout = layout if isinstance(layout, dict) else {}
    raw_archetype = layout.get("selected_archetype") or slide.get("selected_archetype", "")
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
    schema_version = slide.get("schema_version")
    schema_attr = f' data-schema-version="{_safe_text(schema_version)}"' if schema_version else ""
    revision = slide.get("revision")
    revision_attr = f' data-revision="{_safe_text(revision)}"' if revision is not None else ""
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
    cover_image_html = ""
    cover_image = str(slide.get("image_url") or "").strip()
    if role == "title" and cover_image.startswith(("https://", "http://", "data:image/jpeg;base64,")):
        cover_image_html = (
            '<figure class="slide-image slide-image-cover" style="position:absolute;right:4%;top:18%;width:38%;height:54%;overflow:hidden;border-radius:18px;z-index:1;">'
            '<img src="' + _safe_text(cover_image) + '" alt="' + _safe_text(slide.get("image_alt") or "Mavzuga mos muqova rasmi")
            + '" loading="lazy" style="width:100%;height:100%;object-fit:cover;"></figure>'
        )
    cover_main_style = "position:relative;z-index:2;max-width:58%;" if cover_image_html else "position:relative;z-index:2;"
    return (
        f'<article class="slide theme-{theme} role-{role}" data-slide="{number}"'
        f'{layout_attr}{layout_id_attr}{regions_attr}{capacity_attr}{overflow_attr}{source_attr}{schema_attr}{revision_attr}>'
        f'<div class="slide-top"><span>{eyebrow}</span><span>{number:02d}</span></div>'
        f'{cover_image_html}'
        f'<div class="slide-main" style="{cover_main_style}"><div class="slide-copy"><h1>{title}</h1>'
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
    """Render a ten-slide, navigable sample deck using the selected theme tokens."""
    if builtin.is_presenton_template(theme):
        metadata = builtin.get_presenton_metadata(theme)
        return render_deck_html(
            SAMPLE_PREVIEW_SLIDES,
            theme=theme,
            title=str(metadata.get("name") or theme.title()),
        )
    return render_deck_html(SAMPLE_PREVIEW_SLIDES, theme=theme, title="Namuna taqdimot")


def _presenton_theme_css(theme: str) -> str:
    """Build tiny inline CSS tokens from registry metadata without loading template.json."""
    tokens = builtin.get_theme(theme)
    font = "".join(ch for ch in str(tokens["font_family"]) if ch.isalnum() or ch in " ,_-") or "Arial"
    return (
        f'.theme-{theme}' + '{'
        f'--bg-canvas:#{tokens["bg_canvas"]};--bg-card:#{tokens["bg_card"]};'
        f'--bg-card-alt:#{tokens["bg_card_alt"]};--text-primary:#{tokens["text_primary"]};'
        f'--text-muted:#{tokens["text_muted"]};--accent:#{tokens["accent"]};'
        f'--border:#{tokens["border"]};--font-family:"{font}",Arial,sans-serif;'
        f'--radius:{tokens["radius"]};background:var(--bg-canvas);color:var(--text-primary);'
        '}'
    )


def render_deck_html(
    slides: list[dict],
    theme: str = "academic-blue",
    title: str = "Tez Slayd",
    layout_plan: dict | None = None,
    layout_catalog: list[dict] | None = None,
) -> str:
    """Render up to 25 slides using the shared semantic layout plan."""
    if not isinstance(slides, list) or not 10 <= len(slides) <= MAX_SLIDES:
        raise ValueError("Taqdimot 10 tadan 30 tagacha slayd bo‘lishi kerak.")
    if not isinstance(theme, str) or theme not in THEMES:
        raise ValueError(f"Noma’lum dizayn: {theme}")

    clean = []
    role_aliases = {"plan": "agenda", "intro": "introduction"}
    for raw_item in slides:
        item = dict(raw_item) if isinstance(raw_item, dict) else {}
        raw_role = str(item.get("role") or item.get("kind") or "content")
        item["role"] = role_aliases.get(raw_role, raw_role)
        slide_theme = item.get("theme_id")
        if slide_theme is not None and slide_theme != theme:
            raise ValueError("Slayd theme_id qiymati deck theme bilan mos emas.")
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

    catalog_theme = _catalog_theme(theme)
    compatibility_catalog = (
        layout_catalog if isinstance(layout_catalog, list)
        else builtin.build_manifest(catalog_theme)["layout_catalog"]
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
        f'<!doctype html><html lang="uz" data-theme="{_safe_text(theme)}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{_safe_text(title)}</title>'
        '<link rel="stylesheet" href="/miniapp/static/css/themes.css">'
        '<link rel="stylesheet" href="/miniapp/static/css/slide-themes.css">'
        '<link rel="stylesheet" href="/miniapp/static/css/slide-renderer.css">'
        + (f'<style>{_presenton_theme_css(theme)}</style>' if builtin.is_presenton_template(theme) else '')
        + f'</head><body><main class="deck">' + articles + '</main></body></html>'
    )
