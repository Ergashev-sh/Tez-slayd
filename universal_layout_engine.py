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
    def inside_slide(region):
        x, y = _number(region.get("x"), -1), _number(region.get("y"), -1)
        w, h = _number(region.get("width")), _number(region.get("height"))
        return (
            x >= 0 and y >= 0 and w > 0 and h > 0
            and x + w <= width + 0.05 and y + h <= height + 0.05
        )

    valid_text = [r for r in text_regions if inside_slide(r)]
    valid_images = [r for r in image_regions if inside_slide(r)]
    invalid_region_count = (
        sum(1 for r in text_regions if not inside_slide(r))
        + sum(1 for r in image_regions if not inside_slide(r))
    )
    free_space = max(0.0, 1.0 - _number(layout.get("occupied_area_ratio_estimate"), 0.5))
    return {
        "text_regions": valid_text, "image_regions": valid_images,
        "table_count": table_count, "overlap_count": len(overlaps),
        "invalid_region_count": invalid_region_count,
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


def _global_assignment(score_matrix: list[list[float]]) -> list[int | None]:
    """Maximum-score one-to-one assignment using the rectangular Hungarian algorithm.

    Dummy columns allow a safe unassigned result when there are fewer usable
    source slides than output slides. Real source slides are never reused.
    """
    if not score_matrix:
        return []
    row_count = len(score_matrix)
    real_columns = max((len(row) for row in score_matrix), default=0)
    column_count = real_columns + row_count
    if not real_columns:
        return [None] * row_count

    # Hungarian algorithm for n <= m, minimizing cost = 1 - fit score.
    # Dummy columns cost slightly more than a zero-fit real candidate.
    costs = []
    for row in score_matrix:
        values = [1.0 - max(0.0, min(1.0, _number(v))) for v in row]
        values.extend([1.05] * (column_count - len(values)))
        costs.append([0.0] + values)

    u = [0.0] * (row_count + 1)
    v = [0.0] * (column_count + 1)
    p = [0] * (column_count + 1)
    way = [0] * (column_count + 1)
    for i in range(1, row_count + 1):
        p[0] = i
        j0 = 0
        minv = [float("inf")] * (column_count + 1)
        used = [False] * (column_count + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta, j1 = float("inf"), 0
            for j in range(1, column_count + 1):
                if not used[j]:
                    cur = costs[i0 - 1][j] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j], way[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(column_count + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break

    assigned = [None] * row_count
    for j in range(1, column_count + 1):
        if p[j]:
            row_index = p[j] - 1
            col_index = j - 1
            if col_index < real_columns:
                assigned[row_index] = col_index
    return assigned


def build_layout_plan(slides: list[dict], template_info: dict | None = None) -> dict:
    """Create a deterministic, explainable plan with globally unique source slides.

    The assignment maximizes total fit across the whole deck, rather than
    selecting the individually best source slide repeatedly.
    """
    if not isinstance(slides, list) or not slides:
        raise ValueError("Layout reja uchun kamida bitta slayd kerak.")
    template = _dict(template_info)
    source_slides = [s for s in _list(template.get("slides")) if isinstance(s, dict)]
    prepared = []
    score_matrix = []
    for index, raw in enumerate(slides, 1):
        item = _dict(raw)
        intent, confidence, intent_evidence = _intent(item)
        word_count = len(_text(item).split())
        candidates = []
        for source in source_slides:
            metrics = _region_metrics(source, template)
            score, evidence = _score(intent, metrics, word_count, item)
            candidates.append({"source": source, "metrics": metrics, "score": score,
                               "evidence": evidence})
        prepared.append((item, intent, confidence, intent_evidence, word_count, candidates))
        score_matrix.append([candidate["score"] for candidate in candidates])

    assignments = _global_assignment(score_matrix)
    plans = []
    for index, (item, intent, confidence, intent_evidence, word_count, candidates) in enumerate(prepared, 1):
        chosen_index = assignments[index - 1]
        chosen = candidates[chosen_index] if chosen_index is not None and chosen_index < len(candidates) else None
        if chosen:
            source, metrics = chosen["source"], chosen["metrics"]
            score, evidence = chosen["score"], chosen["evidence"]
            safe_text = bool(metrics["text_regions"])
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
            score, selected, source_slide = 0.0, "single_focus", None
            text_regions, image_regions, overlap_count, density = [], [], 0, "unknown"
            fallback = "Noyob manba maketi ajratilmadi; renderer xavfsiz standart layoutdan foydalanadi."
            evidence = ["no_unique_template_assignment"]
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
            "selection_reason": intent_evidence + evidence + (["global_unique_assignment"] if chosen else []),
            "source_template_slide": source_slide,
            "target_regions": {"text": text_regions, "images": image_regions},
            "content_metrics": {"word_count": word_count, "text_region_count": len(text_regions),
                                "image_region_count": len(image_regions), "overlap_count": overlap_count,
                                "invalid_region_count": metrics["invalid_region_count"] if chosen else 0,
                                "visual_density": density},
            "fallback": fallback,
            "preservation": ["Mavjud rang, shrift, fon, rasm va dekorativ obyektlarni o‘zgartirma.",
                             "Matnni faqat ko‘rsatilgan target regionlarga joylashtir."],
        })
    assigned_sources = [p["source_template_slide"] for p in plans if p["source_template_slide"] is not None]
    return {"schema_version": 1, "slide_count": len(slides), "plans": plans,
            "assigned_source_count": len(assigned_sources),
            "source_assignments_unique": len(assigned_sources) == len(set(assigned_sources)),
            "deterministic": True, "renderer_neutral": True}
