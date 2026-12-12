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
    parts = [str(item.get(k) or "") for k in ("title", "body", "subtitle", "text", "quote")]
    parts.extend(str(x) for x in _list(item.get("bullets")))
    parts.extend(str(x) for x in _list(item.get("content")))
    parts.extend(str(x) for x in _list(item.get("steps")))
    parts.extend(str(x) for x in _list(item.get("events")))
    return " ".join(x.strip() for x in parts if x.strip())


def _valid_rows(rows: Any) -> bool:
    values = _list(rows)
    if len(values) < 2 or not all(isinstance(row, (list, tuple)) for row in values):
        return False
    column_count = len(values[0])
    if column_count < 2 or any(len(row) != column_count for row in values):
        return False
    return all(any(str(cell).strip() for cell in row if cell is not None) for row in values)


def _valid_chart_values(values: Any) -> bool:
    items = _list(values)
    if len(items) < 2:
        return False
    units = set()
    missing_units = 0
    for item in items:
        if isinstance(item, dict):
            value = item.get("value")
            unit = item.get("unit")
            if unit is not None and str(unit).strip():
                units.add(str(unit).strip().casefold())
            else:
                missing_units += 1
        else:
            value = item
            missing_units += 1
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        if not (float("-inf") < float(value) < float("inf")):
            return False
    return len(units) <= 1 and (not units or missing_units == 0)


def _valid_sequence(items: Any) -> bool:
    values = _list(items)
    if len(values) < 2:
        return False
    for value in values:
        if isinstance(value, dict):
            if not any(str(value.get(key) or "").strip()
                       for key in ("date", "year", "title", "label", "body", "text")):
                return False
        elif not str(value).strip():
            return False
    return True


def _supported_intent(intent: str, item: dict) -> bool:
    if intent == "chart":
        return _valid_chart_values(item.get("values"))
    if intent == "timeline":
        return _valid_sequence(item.get("events")) or _valid_sequence(item.get("dates"))
    if intent == "process":
        return _valid_sequence(item.get("steps"))
    if intent in {"comparison", "two_column"}:
        sides = _list(item.get("comparison_sides"))
        if len(sides) == 2:
            return all(
                bool(str(side.get("title") or side.get("body") or side.get("text") or "").strip())
                if isinstance(side, dict) else bool(str(side).strip())
                for side in sides
            )
        return _valid_rows(item.get("rows"))
    if intent == "data_table":
        return _valid_rows(item.get("rows"))
    if intent == "quote":
        return bool(str(item.get("quote") or "").strip() and str(item.get("attribution") or "").strip())
    return True


def _valid_comparison_sides(sides: Any) -> bool:
    values = _list(sides)
    if len(values) != 2:
        return False
    for value in values:
        if isinstance(value, dict):
            if not any(str(value.get(key) or "").strip() for key in ("title", "body", "text")):
                return False
        elif not str(value).strip():
            return False
    return True


def _intent(item: dict) -> tuple[str, float, list[str]]:
    explicit = str(item.get("intent") or item.get("archetype") or "").strip().lower()
    aliases = {"data": "data_table", "table": "data_table", "steps": "process",
               "sequence": "process", "photo": "visual_story", "image": "visual_story"}
    explicit = aliases.get(explicit, explicit)
    if explicit in ARCHETYPES:
        return explicit, 1.0, ["explicit_intent"]

    role = str(item.get("role") or "").strip().lower()
    role_aliases = {"plan": "agenda", "intro": "introduction", "table": "data_table", "image": "visual_story"}
    role = role_aliases.get(role, role)
    if role in ROLE_DEFAULTS:
        return ROLE_DEFAULTS[role], 1.0, ["semantic_role"]
    if role in ARCHETYPES:
        return role, 0.95, ["semantic_role_archetype"]

    if _valid_comparison_sides(item.get("comparison_sides")):
        return "comparison", 0.92, ["structured_comparison_sides"]

    text = _text(item).lower()
    if _valid_rows(item.get("rows")):
        return "data_table", 0.94, ["structured_rows"]
    if _valid_chart_values(item.get("values")):
        return "chart", 0.88, ["validated_numeric_values"]
    if _list(item.get("steps")) and len(_list(item.get("steps"))) >= 2:
        return "process", 0.93, ["ordered_steps"]
    if (_list(item.get("dates")) and len(_list(item.get("dates"))) >= 2) or (
        _list(item.get("events")) and len(_list(item.get("events"))) >= 2
    ):
        return "timeline", 0.88, ["chronological_events"]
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
    elements = [item for item in _list(slide.get("elements")) if isinstance(item, dict)]
    text_regions = [item for item in _list(layout.get("text_regions")) if isinstance(item, dict)]
    image_regions = [item for item in _list(layout.get("image_regions")) if isinstance(item, dict)]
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
    table_regions = [
        {"shape_id": e.get("shape_id"), "x": e.get("x", 0), "y": e.get("y", 0),
         "width": e.get("width", 0), "height": e.get("height", 0)}
        for e in elements if e.get("has_table")
    ]
    chart_regions = [
        {"shape_id": e.get("shape_id"), "x": e.get("x", 0), "y": e.get("y", 0),
         "width": e.get("width", 0), "height": e.get("height", 0)}
        for e in elements if e.get("has_chart") or e.get("role") == "chart"
    ]
    visual_regions = [item for item in _list(layout.get("visual_regions")) if isinstance(item, dict)]
    overlaps = _list(layout.get("overlaps"))
    overlap_ids = set()
    for overlap in overlaps:
        if isinstance(overlap, dict):
            overlap_ids.update(
                value for value in (overlap.get("first_shape_id"), overlap.get("second_shape_id"))
                if value is not None
            )
    visual = _dict(layout.get("visual_balance"))
    density = str(visual.get("classification") or "unknown")
    width = _number(template.get("slide_width"), 13.333)
    height = _number(template.get("slide_height"), 7.5)

    def inside_slide(region):
        x, y = _number(region.get("x"), -1), _number(region.get("y"), -1)
        w, h = _number(region.get("width")), _number(region.get("height"))
        return x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= width + 0.05 and y + h <= height + 0.05

    footer_count = sum(1 for region in text_regions if str(region.get("role") or "").lower() == "footer")
    overlap_excluded_count = sum(
        1 for region in text_regions + image_regions + table_regions + chart_regions + visual_regions
        if region.get("shape_id") in overlap_ids
    )
    valid_text = [
        region for region in text_regions
        if inside_slide(region)
        and str(region.get("role") or "").lower() != "footer"
        and region.get("shape_id") not in overlap_ids
    ]
    valid_images = [
        region for region in image_regions
        if inside_slide(region) and region.get("shape_id") not in overlap_ids
    ]
    valid_tables = [
        region for region in table_regions
        if inside_slide(region) and region.get("shape_id") not in overlap_ids
    ]
    valid_charts = [
        region for region in chart_regions
        if inside_slide(region) and region.get("shape_id") not in overlap_ids
    ]
    valid_visuals = [
        region for region in visual_regions
        if inside_slide(region) and region.get("shape_id") not in overlap_ids
    ]
    invalid_region_count = (
        sum(1 for region in text_regions + image_regions + table_regions + chart_regions + visual_regions
            if not inside_slide(region))
    )
    occupied = _number(layout.get("occupied_area_ratio_estimate"), 0.5)
    free_space = max(0.0, min(1.0, 1.0 - occupied))
    return {
        "text_regions": valid_text, "image_regions": valid_images,
        "table_regions": valid_tables, "chart_regions": valid_charts,
        "visual_regions": valid_visuals,
        "table_count": len(valid_tables), "overlap_count": len(overlaps),
        "overlap_excluded_count": overlap_excluded_count,
        "footer_excluded_count": footer_count,
        "invalid_region_count": invalid_region_count,
        "density": density, "free_space_ratio": round(free_space, 3),
        "slide_width": width, "slide_height": height,
    }


def _score(intent: str, metrics: dict, word_count: int, item: dict) -> tuple[float, list[str]]:
    texts, images, tables = metrics["text_regions"], metrics["image_regions"], metrics["table_count"]
    score, evidence = 0.0, []
    if intent == "data_table":
        score += 0.62 if metrics["table_regions"] else 0.0
        evidence.append("table_region" if metrics["table_regions"] else "no_table_region")
    elif intent == "chart":
        chart_available = bool(metrics["chart_regions"] or metrics["visual_regions"])
        score += 0.62 if chart_available else 0.0
        evidence.append("chart_or_reserved_visual_region" if chart_available else "no_chart_placeholder")
    elif intent == "visual_story":
        visual_available = bool(images or metrics["visual_regions"])
        score += 0.55 if visual_available else 0.0
        evidence.append("image_or_reserved_visual_region" if visual_available else "no_image_region")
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
    if not _supported_intent(intent, item):
        score -= 0.45
        evidence.append("missing_or_invalid_structured_content")
    return max(0.0, min(1.0, score)), evidence


def _global_assignment(score_matrix: list[list[float]]) -> list[int | None]:
    """Maximize deck-wide fit while allowing penalized, controlled source reuse.

    Each source slide gets several assignment slots. The first use keeps its
    original score; later uses receive a small penalty so the planner prefers
    variety but can still reuse a suitable layout across a longer deck.
    Dummy slots preserve a safe fallback for weak or invalid candidates.
    """
    if not score_matrix:
        return []
    row_count = len(score_matrix)
    real_columns = max((len(row) for row in score_matrix), default=0)
    if not real_columns:
        return [None] * row_count

    max_reuse = max(1, (row_count + real_columns - 1) // real_columns)
    slot_count = real_columns * max_reuse
    column_count = slot_count + row_count
    repeat_penalty = 0.015

    # Expand each source into ranked reuse slots. The Hungarian assignment
    # still prevents two output slides from taking the same slot.
    costs = []
    for row in score_matrix:
        values = []
        for source_index in range(real_columns):
            score = _number(row[source_index]) if source_index < len(row) else 0.0
            for reuse_index in range(max_reuse):
                adjusted = max(0.0, min(1.0, score) - repeat_penalty * reuse_index)
                values.append(1.0 - adjusted)
        values.extend([0.62] * row_count)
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
            slot_index = j - 1
            if slot_index < slot_count:
                assigned[row_index] = slot_index // max_reuse
    return assigned


def _catalog_repeat_policies() -> dict[str, dict]:
    """Load repeat rules from the canonical builtin catalog without duplicating it."""
    try:
        from src.templates.builtin import _LAYOUT_CATALOG
        return {
            entry["archetype"]: dict(entry.get("repeat_policy") or {})
            for entry in _LAYOUT_CATALOG
            if isinstance(entry, dict) and entry.get("archetype") in ARCHETYPES
        }
    except (ImportError, KeyError, TypeError):
        return {}


def _enforce_repeat_policy(plans: list[dict]) -> None:
    """Apply catalog min_gap/max_per_deck rules to every planned slide."""
    policies = _catalog_repeat_policies()
    alternatives = {
        "title": ["single_focus", "introduction"],
        "agenda": ["single_focus", "two_column"],
        "introduction": ["single_focus", "two_column", "quote"],
        "single_focus": ["two_column", "comparison", "process", "timeline", "quote", "chart", "data_table"],
        "two_column": ["comparison", "single_focus", "quote"],
        "comparison": ["two_column", "single_focus", "quote"],
        "process": ["timeline", "single_focus", "two_column"],
        "timeline": ["process", "single_focus", "two_column"],
        "data_table": ["chart", "single_focus", "two_column"],
        "chart": ["data_table", "single_focus", "two_column"],
        "visual_story": ["single_focus", "two_column", "quote"],
        "quote": ["single_focus", "two_column", "comparison"],
        "conclusion": ["single_focus", "quote", "two_column"],
        "references": ["single_focus", "two_column"],
        "thanks": ["single_focus", "quote"],
    }
    used: dict[str, int] = {}
    history: list[str] = []
    for plan in plans:
        requested = str(plan.get("selected_archetype") or "single_focus")
        candidates = [requested] + alternatives.get(requested, []) + ["single_focus"]
        chosen = None
        for candidate in candidates:
            if candidate not in policies:
                continue
            policy = policies[candidate]
            group = str(policy.get("variant_group") or candidate)
            maximum = policy.get("max_per_deck")
            gap = max(0, int(policy.get("min_gap") or 0))
            recent = history[-(gap + 1):] if gap else []
            if maximum is not None and used.get(candidate, 0) >= int(maximum):
                continue
            if gap and group in {
                str(policies.get(previous, {}).get("variant_group") or previous)
                for previous in recent
            }:
                continue
            chosen = candidate
            break
        if chosen is None:
            chosen = "single_focus"
            plan["fallback"] = (
                (str(plan.get("fallback")) + " ") if plan.get("fallback") else ""
            ) + "Catalog repeat_policy uchun muqobil qolmadi; deterministik single_focus fallback qo'llandi."
            plan.setdefault("selection_reason", []).append("repeat_policy_terminal_fallback")
        elif chosen != requested:
            plan["fallback"] = (
                (str(plan.get("fallback")) + " ") if plan.get("fallback") else ""
            ) + f"repeat_policy cheklovi sabab '{requested}' o'rniga '{chosen}' tanlandi."
            plan.setdefault("selection_reason", []).append("repeat_policy_alternative")
        plan["selected_archetype"] = chosen
        plan["repeat_policy"] = dict(policies.get(chosen) or {})
        used[chosen] = used.get(chosen, 0) + 1
        history.append(chosen)


def build_layout_plan(slides: list[dict], template_info: dict | None = None) -> dict:
    """Create a deterministic, explainable plan with controlled source reuse.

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

    if template.get("fixed_slide_order") is True:
        assignments = [index if index < len(source_slides) else None for index in range(len(slides))]
    else:
        assignments = _global_assignment(score_matrix)
    plans = []
    for index, (item, intent, confidence, intent_evidence, word_count, candidates) in enumerate(prepared, 1):
        chosen_index = assignments[index - 1]
        chosen = candidates[chosen_index] if chosen_index is not None and chosen_index < len(candidates) else None
        if chosen:
            source, metrics = chosen["source"], chosen["metrics"]
            score, evidence = chosen["score"], chosen["evidence"]
            safe_text = bool(metrics["text_regions"])
            safe_visual = bool(metrics["image_regions"] or metrics["visual_regions"])
            safe_table = bool(metrics["table_regions"])
            safe_chart = bool(metrics["chart_regions"] or metrics["visual_regions"])
            fallback = None
            selected = intent
            if not (safe_text or (intent == "data_table" and safe_table)
                    or (intent == "chart" and safe_chart)
                    or (intent == "visual_story" and safe_visual)) and intent not in {"thanks"}:
                selected = "single_focus"
                fallback = "Shablonda xavfsiz matn hududi aniqlanmadi; renderer standart matn fallbackidan foydalanishi kerak."
            elif intent == "data_table" and not metrics["table_count"]:
                selected = "single_focus"
                fallback = "Shablonda jadval yo‘q; matnli fallback ishlatiladi."
            elif intent == "chart" and not (metrics["chart_regions"] or metrics["visual_regions"]):
                selected = "single_focus"
                fallback = "Shablonda haqiqiy diagramma yoki maxsus vizual hudud yo‘q; matnli fallback ishlatiladi."
            elif intent in {"comparison", "two_column"} and len(metrics["text_regions"]) < 2:
                selected = "single_focus"
                fallback = "Taqqoslash uchun ikkita alohida matn hududi yo‘q; bir ustunli fallback ishlatiladi."
            elif intent in {"process", "timeline"} and len(metrics["text_regions"]) < 2:
                selected = "single_focus"
                fallback = "Ketma-ketlik uchun yetarli hudud yo‘q; bir ustunli fallback ishlatiladi."
            source_slide = source.get("slide")
            if not isinstance(source_slide, int) or isinstance(source_slide, bool) or source_slide < 1:
                source_slide = chosen_index + 1
            text_regions = deepcopy(metrics["text_regions"])
            image_regions = deepcopy(metrics["image_regions"])
            table_regions = deepcopy(metrics["table_regions"])
            chart_regions = deepcopy(metrics["chart_regions"])
            visual_regions = deepcopy(metrics["visual_regions"])
            overlap_count = metrics["overlap_count"]
            density = metrics["density"]
            capacity = sum(_number(region.get("word_capacity")) for region in text_regions)
            capacity_ratio = (word_count / capacity) if capacity > 0 else None
            if capacity_ratio is not None and capacity_ratio > 1.25:
                fallback = "Matn hajmi tanlangan maket sig‘imidan katta; mazmunni qisqartirish yoki boshqa maket tanlash kerak."
        else:
            metrics = candidates[0]["metrics"] if candidates else {}
            score, source_slide = 0.0, None
            overlap_count = metrics.get("overlap_count", 0)
            density = metrics.get("density", "unknown")
            builtin = template.get("renderer") == "builtin_html"
            selected = intent if builtin and _supported_intent(intent, item) else "single_focus"
            text_regions, image_regions, table_regions, chart_regions, visual_regions = [], [], [], [], []
            density, capacity, capacity_ratio = metrics.get("density", "unknown"), 0, None
            fallback = (
                "HTML ichki arxetipi ishlatiladi; yuklangan PPTX geometriyasi talab qilinmaydi."
                if builtin else
                "Mos va xavfsiz manba maketi topilmadi; renderer standart fallback layoutidan foydalanadi."
            )
            evidence = ["builtin_renderer_archetype" if builtin else "no_unique_template_assignment"]
        if not _supported_intent(intent, item):
            fallback = fallback or "Kerakli tuzilmali ma’lumot yo‘q yoki yaroqsiz; sodda matn layouti tanlandi."
            selected = "single_focus"
        plans.append({
            "output_slide": index,
            "semantic_role": str(item.get("role") or "content"),
            "content_intent": intent,
            "selected_archetype": selected,
            "confidence": round(confidence, 3),
            "fit_score": round(score, 3),
            "selection_reason": intent_evidence + evidence + (["controlled_source_reuse"] if chosen else []),
            "source_template_slide": source_slide,
            "target_regions": {"text": text_regions, "images": image_regions,
                               "tables": table_regions, "charts": chart_regions,
                               "visuals": visual_regions},
            "content_metrics": {"word_count": word_count, "text_region_count": len(text_regions),
                                "image_region_count": len(image_regions), "table_region_count": len(table_regions),
                                "chart_region_count": len(chart_regions), "visual_region_count": len(visual_regions),
                                "overlap_count": overlap_count,
                                "invalid_region_count": metrics.get("invalid_region_count", 0),
                                "overlap_excluded_count": metrics.get("overlap_excluded_count", 0),
                                "footer_excluded_count": metrics.get("footer_excluded_count", 0),
                                "free_space_ratio": metrics.get("free_space_ratio", 0),
                                "text_capacity_words": capacity, "capacity_ratio": round(capacity_ratio, 3) if capacity_ratio is not None else None,
                                "visual_density": density},
            "fallback": fallback,
            "preservation": ["Mavjud rang, shrift, fon, rasm va dekorativ obyektlarni o‘zgartirma.",
                             "Matnni faqat ko‘rsatilgan target regionlarga joylashtir."],
        })
    _enforce_repeat_policy(plans)
    assigned_sources = [p["source_template_slide"] for p in plans if p["source_template_slide"] is not None]
    return {"schema_version": 1, "slide_count": len(slides), "plans": plans,
            "assigned_source_count": len(assigned_sources),
            "source_assignments_unique": len(assigned_sources) == len(set(assigned_sources)),
            "source_reuse_count": len(assigned_sources) - len(set(assigned_sources)),
            "unassigned_slide_count": sum(1 for plan in plans if plan["source_template_slide"] is None),
            "deterministic": True, "renderer_neutral": True}
