"""Universal, deterministic and geometry-aware slide layout planner.

This module plans compositions only. It never edits PPTX objects or changes a
template's visual identity. Both PPTX and HTML renderers can consume its JSON-safe
output contract.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

ARCHETYPES = {
    "title", "agenda", "introduction", "single_focus", "two_column",
    "comparison", "process", "timeline", "data_table", "chart",
    "visual_story", "quote", "conclusion", "references", "thanks",
}
ROLE_DEFAULTS = {
    "title": "title", "agenda": "agenda", "introduction": "introduction",
    "conclusion": "conclusion", "references": "references", "thanks": "thanks",
}
TEXT_ROLES = {"title", "main_content", "content", "small_text", "label", "footer"}


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _number(value: Any, default: float = 0.0) -> float:
    if isinstance(value, bool):
        return default
    try:
        result = float(value)
        return result if result == result and abs(result) != float("inf") else default
    except (TypeError, ValueError, OverflowError):
        return default


def _text(item: dict) -> str:
    parts = [str(item.get(k) or "") for k in ("title", "body", "subtitle", "text")]
    parts.extend(str(x) for x in _list(item.get("bullets")))
    return " ".join(x.strip() for x in parts if x.strip())


def _intent(item: dict) -> tuple[str, float, list[str]]:
    explicit = str(item.get("intent") or item.get("archetype") or "").strip().lower()
    aliases = {"data": "data_table", "table": "data_table", "steps": "process",
               "sequence": "process", "photo": "visual_story", "image": "visual_story"}
    explicit = aliases.get(explicit, explicit)
    if explicit in ARCHETYPES:
        return explicit, 1.0, ["explicit_intent"]

    role = str(item.get("role") or "").lower()
    if role in ROLE_DEFAULTS:
        return ROLE_DEFAULTS[role], 1.0, ["semantic_role"]

    text = _text(item).lower()
    if _list(item.get("rows")):
        return "data_table", 0.94, ["structured_rows"]
    if _list(item.get("values")) and len(_list(item.get("values"))) >= 2:
        return "chart", 0.88, ["multiple_values"]
    if _list(item.get("steps")) and len(_list(item.get("steps"))) >= 2:
        return "process", 0.93, ["ordered_steps"]
    if _list(item.get("dates")) and len(_list(item.get("dates"))) >= 2:
        return "timeline", 0.88, ["chronological_dates"]
    if item.get("image") or item.get("image_url") or item.get("image_ref"):
        return "visual_story", 0.85, ["image_asset_present"]
    if item.get("quote") and item.get("attribution"):
        return "quote", 0.9, ["attributed_quote"]
    if any(w in text for w in ("taqqoslash", "farqlari", "afzalliklari va kamchiliklari")):
        return "comparison", 0.62, ["comparison_language"]
    if any(w in text for w in ("bosqichma-bosqich", "jarayon", "ketma-ket")):
        return "process", 0.58, ["process_language"]
    return "single_focus", 0.45, ["conservative_text_fallback"]


def _region_metrics(slide: dict, template: dict) -> dict:
    layout = _dict(slide.get("layout"))
    elements = _list(slide.get("elements"))
    text_regions = _list(layout.get("text_regions"))
    image_regions = _list(layout.get("image_regions"))
    roles = _dict(layout.get("roles"))
    if not text_regions:
        text_regions = [
            {"shape_id": e.get("shape_id"), "role": e.get("role"),
             "word_capacity": e.get("word_capacity", 0),
             "x": e.get("x", 0), "y": e.get("y", 0),
             "width": e.get("width", 0), "height": e.get("height", 0)}
            for e in elements if e.get("has_text") and not e.get("has_table")
        ]
    if not image_regions:
        image_regions = [
            {"shape_id": e.get("shape_id"), "x": e.get("x", 0), "y": e.get("y", 0),
             "width": e.get("width", 0), "height": e.get("height", 0)}
            for e in elements if e.get("is_picture")
        ]
    tables = [e for e in elements if e.get("has_table")]
    table_count = max(int(_number(roles.get("table"))), len(tables))
    overlaps = _list(layout.get("overlaps"))
    visual = _dict(layout.get("visual_balance"))
    density = str(visual.get("classification") or "unknown")
    width = _number(template.get("slide_width"), 13.333)
    height = _number(template.get("slide_height"), 7.5)
    valid_text = [r for r in text_regions if _number(r.get("width")) > 0 and _number(r.get("height")) > 0]
    valid_images = [r for r in image_regions if _number(r.get("width")) > 0 and _number(r.get("height")) > 0]
    free_space = max(0.0, 1.0 - _number(layout.get("occupied_area_ratio_estimate"), 0.5))
    return {
        "text_regions": valid_text, "image_regions": valid_images,
        "table_count": table_count, "overlap_count": len(overlaps),
        "density": density, "free_space_ratio": round(free_space, 3),
        "slide_width": width, "slide_height": height,
    }


def _score(intent: str, metrics: dict, word_count: int, item: dict) -> tuple[float, list[str]]:
    texts, images, tables = metrics["text_regions"], metrics["image_regions"], metrics["table_count"]
    score, evidence = 0.0, []
    if intent == "data_table":
        score += 0.55 if tables else 0.0
        evidence.append("table_region" if tables else "no_table_region")
    elif intent == "chart":
        score += 0.52 if tables == 0 and (images or len(texts) >= 2) else 0.12
        evidence.append("chart_area_candidate" if images or len(texts) >= 2 else "limited_visual_regions")
    elif intent == "visual_story":
        score += 0.55 if images else 0.0
        evidence.append("image_region" if images else "no_image_region")
    elif intent in {"comparison", "two_column"}:
        score += 0.42 if len(texts) >= 2 else 0.0
        score += 0.12 if len(texts) >= 3 else 0.0
        evidence.append("multiple_text_regions" if len(texts) >= 2 else "single_text_region")
    elif intent in {"process", "timeline"}:
        score += 0.35 if len(texts) >= 2 else 0.0
        score += 0.12 if len(texts) >= 3 else 0.0
        evidence.append("sequence_regions" if len(texts) >= 2 else "limited_sequence_regions")
    elif intent == "quote":
        score += 0.25 if texts else 0.0
        evidence.append("text_region" if texts else "no_text_region")
    else:
        score += 0.32 if texts else 0.0
        evidence.append("text_region" if texts else "no_text_region")

    capacities = [_number(r.get("word_capacity")) for r in texts if _number(r.get("word_capacity")) > 0]
    capacity = sum(capacities) if capacities else 0
    if capacity and word_count:
        ratio = word_count / capacity
        score += 0.22 if ratio <= 1 else max(0.0, 0.22 - (ratio - 1) * 0.2)
        evidence.append("text_capacity_fit" if ratio <= 1 else "text_capacity_pressure")
    elif texts:
        score += 0.08
        evidence.append("capacity_unknown")

    score += 0.08 if metrics["density"] == "balanced" else (0.03 if metrics["density"] == "sparse" else 0.0)
    if metrics["overlap_count"]:
        score -= min(0.35, 0.12 * metrics["overlap_count"])
        evidence.append("overlap_penalty")
    if intent in {"comparison", "two_column"} and item.get("comparison_sides") and len(_list(item.get("comparison_sides"))) != 2:
        score -= 0.3
        evidence.append("invalid_comparison_sides")
    if intent == "chart" and not _list(item.get("values")):
        score -= 0.35
        evidence.append("chart_without_structured_values")
    if intent == "timeline" and not (_list(item.get("dates")) or _list(item.get("events"))):
        score -= 0.3
        evidence.append("timeline_without_events")
    return max(0.0, min(1.0, score)), evidence


def build_layout_plan(slides: list[dict], template_info: dict | None = None) -> dict:
    """Create one explainable layout decision per output slide.

    slides are semantic content dictionaries in presentation order. template_info
    is the output of presentation.inspect_template().
    """
    if not isinstance(slides, list) or not slides:
        raise ValueError("Layout reja uchun kamida bitta slayd kerak.")
    template = _dict(template_info)
    source_slides = [s for s in _list(template.get("slides")) if isinstance(s, dict)]
    plans = []
    for index, raw in enumerate(slides, 1):
        item = _dict(raw)
        intent, confidence, intent_evidence = _intent(item)
        word_count = len(_text(item).split())
        candidates = []
        for source in source_slides:
            metrics = _region_metrics(source, template)
            score, evidence = _score(intent, metrics, word_count, item)
            candidates.append((score, -int(_number(source.get("slide"), 0)), source, metrics, evidence))
        candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)
        chosen = candidates[0] if candidates else None
        if chosen:
            score, _order, source, metrics, evidence = chosen
            safe_text = bool(metrics["text_regions"])
            safe_visual = bool(metrics["image_regions"] or metrics["table_count"])
            fallback = None
            selected = intent
            if not safe_text and intent not in {"thanks"}:
                selected = "single_focus"
                fallback = "Shablonda xavfsiz matn hududi aniqlanmadi; renderer standart matn fallbackidan foydalanishi kerak."
            elif intent == "data_table" and not metrics["table_count"]:
                selected = "single_focus"
                fallback = "Shablonda jadval yo‘q; matnli fallback ishlatiladi."
            elif intent == "chart" and not (metrics["image_regions"] or len(metrics["text_regions"]) >= 2):
                selected = "single_focus"
                fallback = "Diagramma uchun yetarli vizual hudud yo‘q; matnli fallback ishlatiladi."
            elif intent in {"comparison", "two_column"} and len(metrics["text_regions"]) < 2:
                selected = "single_focus"
                fallback = "Taqqoslash uchun ikkita alohida matn hududi yo‘q; bir ustunli fallback ishlatiladi."
            elif intent in {"process", "timeline"} and len(metrics["text_regions"]) < 2:
                selected = "single_focus"
                fallback = "Ketma-ketlik uchun yetarli hudud yo‘q; bir ustunli fallback ishlatiladi."
            source_slide = source.get("slide")
            text_regions = deepcopy(metrics["text_regions"])
            image_regions = deepcopy(metrics["image_regions"])
            overlap_count = metrics["overlap_count"]
            density = metrics["density"]
        else:
            score, selected, source_slide = 0.0, intent, None
            text_regions, image_regions, overlap_count, density = [], [], 0, "unknown"
            fallback = "Shablon geometriyasi berilmagan; renderer o‘zining xavfsiz standart layoutidan foydalanadi."
            evidence = ["no_template_geometry"]
        if intent in {"chart", "timeline", "comparison"} and not (
            (intent == "chart" and _list(item.get("values")))
            or (intent == "timeline" and (_list(item.get("dates")) or _list(item.get("events"))))
            or (intent == "comparison" and (_list(item.get("comparison_sides")) or _list(item.get("rows"))))
        ):
            fallback = fallback or "Tuzilmali ma’lumot yetarli emas; fakt yoki qiymat to‘qimaslik uchun sodda matn layouti tanlanadi."
            selected = "single_focus"
        plans.append({
            "output_slide": index,
            "semantic_role": str(item.get("role") or "content"),
            "content_intent": intent,
            "selected_archetype": selected,
            "confidence": round(confidence, 3),
            "fit_score": round(score, 3),
            "selection_reason": intent_evidence + evidence,
            "source_template_slide": source_slide,
            "target_regions": {"text": text_regions, "images": image_regions},
            "content_metrics": {"word_count": word_count, "text_region_count": len(text_regions),
                                "image_region_count": len(image_regions), "overlap_count": overlap_count,
                                "visual_density": density},
            "fallback": fallback,
            "preservation": ["Mavjud rang, shrift, fon, rasm va dekorativ obyektlarni o‘zgartirma.",
                             "Matnni faqat ko‘rsatilgan target regionlarga joylashtir."],
        })
    return {"schema_version": 1, "slide_count": len(slides), "plans": plans,
            "deterministic": True, "renderer_neutral": True}
