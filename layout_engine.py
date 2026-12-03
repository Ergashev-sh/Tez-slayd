"""Lightweight slide layout analysis for Tez Slayd.

The module describes existing template geometry; it does not redesign or move
objects. It uses only the standard library and is safe for constrained hosting.
"""
from __future__ import annotations

from collections import Counter


def _intersects(a: dict, b: dict) -> bool:
    return (
        a["x"] < b["x"] + b["width"]
        and a["x"] + a["width"] > b["x"]
        and a["y"] < b["y"] + b["height"]
        and a["y"] + a["height"] > b["y"]
    )


def classify_element(element: dict, slide_width: float, slide_height: float) -> str:
    """Assign a conservative semantic role from shape type and geometry."""
    if element.get("has_table"):
        return "table"
    if element.get("has_chart"):
        return "chart"
    if element.get("is_picture"):
        return "image"
    if not element.get("has_text"):
        return "decoration"

    x, y = element.get("x", 0), element.get("y", 0)
    width, height = element.get("width", 0), element.get("height", 0)
    text = (element.get("text") or "").strip()
    words = len(text.split())

    if y >= slide_height * 0.88 or "footer" in element.get("name", "").lower():
        return "footer"
    if y <= slide_height * 0.25 and height <= slide_height * 0.18 and words <= 14:
        return "title"
    if width <= slide_width * 0.3 and height <= slide_height * 0.45 and words <= 18:
        return "label"
    if width >= slide_width * 0.65 and height >= slide_height * 0.3:
        return "main_content"
    if width >= slide_width * 0.25 and height >= slide_height * 0.15:
        return "content"
    return "small_text"


def analyze_slide_layout(elements: list[dict], slide_width: float, slide_height: float) -> dict:
    """Summarize content regions, visual assets, overlap and usable space."""
    enriched = []
    for element in elements:
        item = dict(element)
        item["role"] = classify_element(item, slide_width, slide_height)
        enriched.append(item)

    counts = Counter(item["role"] for item in enriched)
    content_items = [
        item for item in enriched
        if item["role"] not in {"decoration", "footer"}
        and item["width"] > 0 and item["height"] > 0
    ]
    overlaps = []
    for index, first in enumerate(content_items):
        for second in content_items[index + 1:]:
            if _intersects(first, second):
                overlaps.append({
                    "first_shape_id": first["shape_id"],
                    "second_shape_id": second["shape_id"],
                    "type": "content_overlap",
                })

    image_regions = [
        {
            "shape_id": item["shape_id"],
            "x": item["x"], "y": item["y"],
            "width": item["width"], "height": item["height"],
        }
        for item in enriched if item["role"] == "image"
    ]
    table_regions = [
        {"shape_id": item["shape_id"], "x": item["x"], "y": item["y"],
         "width": item["width"], "height": item["height"]}
        for item in enriched if item["role"] == "table"
    ]
    chart_regions = [
        {"shape_id": item["shape_id"], "x": item["x"], "y": item["y"],
         "width": item["width"], "height": item["height"]}
        for item in enriched if item["role"] == "chart"
    ]
    text_regions = [
        {
            "shape_id": item["shape_id"],
            "role": item["role"],
            "word_capacity": item.get("word_capacity", 0),
            "x": item["x"], "y": item["y"],
            "width": item["width"], "height": item["height"],
        }
        for item in enriched if item["role"] in {
            "title", "main_content", "content", "small_text", "label", "footer"
        }
    ]

    slide_area = max(0.01, slide_width * slide_height)
    occupied_area = sum(
        min(item["width"], slide_width) * min(item["height"], slide_height)
        for item in content_items
    )
    density = min(1.0, occupied_area / slide_area)
    if density < 0.22:
        balance = "sparse"
        balance_advice = "Maketda bo‘sh joy ko‘p: mavjud matn hududlarini mazmun bilan to‘ldir, lekin yangi obyekt qo‘shma."
    elif density > 0.72:
        balance = "dense"
        balance_advice = "Maket zich: matnni ixcham tut va faqat eng muhim fikrlarni joylashtir."
    else:
        balance = "balanced"
        balance_advice = "Maket zichligi muvozanatli: mavjud matn va vizual hududlar nisbatini saqla."

    return {
        "roles": dict(counts),
        "text_regions": text_regions,
        "image_regions": image_regions,
        "table_regions": table_regions,
        "chart_regions": chart_regions,
        "overlaps": overlaps,
        "visual_balance": {
            "classification": balance,
            "occupied_area_ratio_estimate": round(density, 3),
            "text_region_count": len(text_regions),
            "image_region_count": len(image_regions),
            "overlap_count": len(overlaps),
            "advice": balance_advice,
        },
        "occupied_area_ratio_estimate": round(density, 3),
        "recommendation": (
            "Preserve all existing objects. Fill only the identified text regions; "
            "do not place text over image regions or decorative elements. "
            + balance_advice
        ),
    }
