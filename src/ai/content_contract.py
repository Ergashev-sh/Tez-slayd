"""Validated, provider-neutral contract for AI-generated presentations.

The contract deliberately uses the Python standard library so it can be imported
without adding a runtime dependency. It validates data; it never renders HTML/PPTX.
"""
from __future__ import annotations

import math
import re
from typing import Any
from urllib.parse import urlparse

from universal_layout_engine import ARCHETYPES as RENDERABLE_ARCHETYPES

SCHEMA_VERSION = "1.0"
LANGUAGE = "uz-Latn"
MIN_SLIDES = 10
MAX_SLIDES = 30

SLIDE_ROLES = frozenset({
    "cover", "agenda", "introduction", "concept", "process",
    "comparison", "statistic", "case_study", "conclusion",
    "references", "thanks",
})
VISUAL_INTENTS = frozenset({
    "image", "chart", "table", "timeline", "diagram", "comparison", "none",
})
# Only archetypes with complete builtin catalog metadata and deterministic
# HTML + native PPTX rendering are accepted by the contract.
LAYOUT_ARCHETYPES = frozenset(RENDERABLE_ARCHETYPES)
GAMMA_LAYOUT_MAP = {
    "cover": "title",
    "hero_title": "title",
    "split_image": "visual_story",
    "split_image_text": "visual_story",
    "bento_3": "single_focus",
    "bento_4": "two_column",
    "bento_grid": "two_column",
    "timeline_steps": "timeline",
    "big_stats": "chart",
    "comparison": "comparison",
    "comparison_columns": "comparison",
    "key_takeaway_quote": "quote",
    "chart_insight": "chart",
}
GAMMA_LAYOUT_REQUIRED_INTENT = {
    "split_image": "image",
    "split_image_text": "image",
    "timeline_steps": "timeline",
    "big_stats": "chart",
    "comparison": "comparison",
    "comparison_columns": "comparison",
    "chart_insight": "chart",
}
BLOCK_TYPES = frozenset({"paragraph", "bullets", "quote", "table"})


class ContractError(ValueError):
    """Raised when an AI presentation payload violates the content contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ContractError(message)


def _text(value: Any, field: str, *, maximum: int, minimum: int = 1) -> str:
    _require(isinstance(value, str), f"{field} matn bo‘lishi kerak.")
    value = value.strip()
    _require(minimum <= len(value) <= maximum,
             f"{field} uzunligi {minimum}–{maximum} belgi oralig‘ida bo‘lishi kerak.")
    return value


def _unique_text_list(value: Any, field: str, *, maximum_items: int = 12) -> list[str]:
    _require(isinstance(value, list), f"{field} ro‘yxat bo‘lishi kerak.")
    _require(1 <= len(value) <= maximum_items,
             f"{field} 1–{maximum_items} ta elementdan iborat bo‘lishi kerak.")
    result = [_text(item, f"{field}[{i}]", maximum=500) for i, item in enumerate(value)]
    _require(len({item.casefold() for item in result}) == len(result),
             f"{field} ichida takroriy element bor.")
    return result


def _normalize_visual_data(intent: str, value: Any, field: str) -> dict | None:
    """Validate intent-specific data using the same shapes consumed by the layout planner."""
    if intent == "none":
        _require(not value, f"{field}: visual_intent='none' bo‘lsa visual_data bo‘sh bo‘lishi kerak.")
        return None

    _require(isinstance(value, dict), f"{field} {intent} uchun obyekt bo‘lishi kerak.")

    if intent == "image":
        return {"image_alt": _text(value.get("image_alt"), f"{field}.image_alt", maximum=500)}

    if intent == "chart":
        values = value.get("values")
        _require(isinstance(values, list) and 2 <= len(values) <= 8,
                 f"{field}.values 2–8 ta nuqtadan iborat bo‘lishi kerak.")
        clean_values = []
        units = set()
        has_unit = []
        for index, item in enumerate(values):
            prefix = f"{field}.values[{index}]"
            _require(isinstance(item, dict), f"{prefix} obyekt bo‘lishi kerak.")
            label = _text(item.get("label"), f"{prefix}.label", maximum=100)
            number = item.get("value")
            finite_number = False
            if isinstance(number, (int, float)) and not isinstance(number, bool):
                try:
                    finite_number = math.isfinite(float(number))
                except (OverflowError, ValueError):
                    finite_number = False
            _require(finite_number, f"{prefix}.value chekli son bo‘lishi kerak.")
            unit = item.get("unit")
            if unit is not None:
                unit = _text(unit, f"{prefix}.unit", maximum=40)
                units.add(unit.casefold())
            has_unit.append(unit is not None)
            clean_values.append({"label": label, "value": number, **({"unit": unit} if unit else {})})
        _require(len(units) <= 1 and (not units or all(has_unit)),
                 f"{field}.values birliklari bir xil bo‘lishi yoki umuman berilmasligi kerak.")
        return {"values": clean_values}

    if intent == "table":
        headers = _unique_text_list(value.get("headers"), f"{field}.headers", maximum_items=8)
        rows = value.get("rows")
        _require(isinstance(rows, list) and 2 <= len(rows) <= 20,
                 f"{field}.rows 2–20 qator bo‘lishi kerak.")
        clean_rows = []
        for row_index, row in enumerate(rows):
            _require(isinstance(row, list) and len(row) == len(headers),
                     f"{field}.rows[{row_index}] ustunlar soni headers bilan teng bo‘lishi kerak.")
            clean_rows.append([
                _text(cell, f"{field}.rows[{row_index}][{col}]", maximum=500)
                for col, cell in enumerate(row)
            ])
        return {"headers": headers, "rows": clean_rows}

    if intent in {"timeline", "diagram"}:
        key = "events" if intent == "timeline" else "steps"
        items = value.get(key)
        _require(isinstance(items, list) and 2 <= len(items) <= 8,
                 f"{field}.{key} 2–8 ta elementdan iborat bo‘lishi kerak.")
        clean_items = []
        for index, item in enumerate(items):
            prefix = f"{field}.{key}[{index}]"
            _require(isinstance(item, dict), f"{prefix} obyekt bo‘lishi kerak.")
            clean = {}
            for name in (("date", "title", "body") if intent == "timeline" else ("title", "body")):
                if item.get(name) is not None:
                    clean[name] = _text(item[name], f"{prefix}.{name}", maximum=500)
            _require(bool(clean.get("title") or clean.get("body")),
                     f"{prefix} title yoki body maydonidan kamida bittasini talab qiladi.")
            clean_items.append(clean)
        return {key: clean_items}

    if intent == "comparison":
        sides = value.get("comparison_sides")
        _require(isinstance(sides, list) and len(sides) == 2,
                 f"{field}.comparison_sides aynan 2 tomondan iborat bo‘lishi kerak.")
        clean_sides = []
        for index, side in enumerate(sides):
            prefix = f"{field}.comparison_sides[{index}]"
            _require(isinstance(side, dict), f"{prefix} obyekt bo‘lishi kerak.")
            clean = {}
            for name in ("title", "body"):
                if side.get(name) is not None:
                    clean[name] = _text(side[name], f"{prefix}.{name}", maximum=500)
            if side.get("bullets") is not None:
                clean["bullets"] = _unique_text_list(side["bullets"], f"{prefix}.bullets", maximum_items=8)
            _require(bool(clean.get("title") or clean.get("body") or clean.get("bullets")),
                     f"{prefix} mazmunli matn talab qiladi.")
            clean_sides.append(clean)
        return {"comparison_sides": clean_sides}

    raise ContractError(f"{field}: qo‘llab-quvvatlanmaydigan visual_intent: {intent!r}")


def _normalize_gamma_cards(value: Any, field: str) -> list[dict]:
    """Validate optional Gamma card payloads without requiring them on legacy slides."""
    if value is None:
        return []
    _require(isinstance(value, list) and 3 <= len(value) <= 4,
             f"{field} 3–4 ta kartochkadan iborat bo‘lishi kerak.")
    cards = []
    for index, card in enumerate(value):
        prefix = f"{field}[{index}]"
        _require(isinstance(card, dict), f"{prefix} obyekt bo‘lishi kerak.")
        icon = _text(card.get("icon"), f"{prefix}.icon", maximum=8)
        heading = _text(card.get("heading"), f"{prefix}.heading", maximum=60)
        _require(2 <= len(heading.split()) <= 4,
                 f"{prefix}.heading 2–4 so‘zdan iborat bo‘lishi kerak.")
        body = _text(card.get("body"), f"{prefix}.body", maximum=500)
        word_count = len(body.split())
        _require(15 <= word_count <= 25,
                 f"{prefix}.body 15–25 so‘zdan iborat bo‘lishi kerak.")
        clean = {"icon": icon, "heading": heading, "body": body}
        metric = card.get("metric_or_badge")
        if metric is not None:
            clean["metric_or_badge"] = _text(metric, f"{prefix}.metric_or_badge", maximum=50)
        cards.append(clean)
    return cards


def validate_presentation(payload: Any, *, expected_slide_count: int | None = None) -> dict:
    """Validate and normalize one complete AI-generated presentation payload.

    Unknown keys are discarded intentionally: downstream code receives only
    the fields defined by this version of the contract.
    """
    _require(isinstance(payload, dict), "Taqdimot natijasi JSON obyekt bo‘lishi kerak.")
    version = payload.get("schema_version", SCHEMA_VERSION)
    _require(version == SCHEMA_VERSION, f"Qo‘llab-quvvatlanmaydigan schema_version: {version!r}")

    language = payload.get("language", LANGUAGE)
    _require(language == LANGUAGE, f"language '{LANGUAGE}' bo‘lishi kerak.")

    topic = _text(payload.get("topic"), "topic", maximum=300)
    title = _text(payload.get("title"), "title", maximum=160)
    audience = _text(payload.get("audience_level", "Talabalar"), "audience_level", maximum=80)

    slide_count = payload.get("slide_count")
    _require(type(slide_count) is int and MIN_SLIDES <= slide_count <= MAX_SLIDES,
             f"slide_count {MIN_SLIDES}–{MAX_SLIDES} oralig‘idagi butun son bo‘lishi kerak.")
    if expected_slide_count is not None:
        _require(type(expected_slide_count) is int and slide_count == expected_slide_count,
                 "AI yaratgan slaydlar soni foydalanuvchi tanlagan songa teng emas.")

    slides = payload.get("slides")
    _require(isinstance(slides, list) and len(slides) == slide_count,
             "slides soni slide_count qiymatiga aynan teng bo‘lishi kerak.")

    normalized_slides: list[dict] = []
    seen_ids: set[str] = set()
    seen_titles: set[str] = set()
    for index, slide in enumerate(slides, start=1):
        prefix = f"slides[{index - 1}]"
        _require(isinstance(slide, dict), f"{prefix} obyekt bo‘lishi kerak.")
        slide_id = _text(slide.get("slide_id", f"slide-{index}"), f"{prefix}.slide_id", maximum=64)
        _require(re.fullmatch(r"[A-Za-z0-9_-]+", slide_id) is not None,
                 f"{prefix}.slide_id faqat lotin harflari, raqam, '_' va '-' ishlatishi mumkin.")
        _require(slide_id not in seen_ids, f"Takroriy slide_id: {slide_id}")
        seen_ids.add(slide_id)

        role = slide.get("role")
        _require(isinstance(role, str) and role in SLIDE_ROLES, f"{prefix}.role ruxsat etilmagan: {role!r}")
        slide_title = _text(slide.get("title"), f"{prefix}.title", maximum=120)
        title_key = re.sub(r"\s+", " ", slide_title.casefold())
        _require(title_key not in seen_titles, f"Takroriy slayd sarlavhasi: {slide_title}")
        seen_titles.add(title_key)
        key_message = _text(slide.get("key_message"), f"{prefix}.key_message", maximum=500)

        blocks = slide.get("body_blocks", [])
        _require(isinstance(blocks, list) and len(blocks) <= 12,
                 f"{prefix}.body_blocks 0–12 ta blokdan iborat bo‘lishi kerak.")
        normalized_blocks = []
        for block_index, block in enumerate(blocks):
            block_prefix = f"{prefix}.body_blocks[{block_index}]"
            _require(isinstance(block, dict), f"{block_prefix} obyekt bo‘lishi kerak.")
            block_type = block.get("type")
            _require(isinstance(block_type, str) and block_type in BLOCK_TYPES, f"{block_prefix}.type noto‘g‘ri.")
            if block_type in {"paragraph", "quote"}:
                normalized_blocks.append({
                    "type": block_type,
                    "text": _text(block.get("text"), f"{block_prefix}.text", maximum=3000),
                })
            elif block_type == "bullets":
                normalized_blocks.append({
                    "type": "bullets",
                    "items": _unique_text_list(block.get("items"), f"{block_prefix}.items"),
                })
            else:
                headers = _unique_text_list(block.get("headers"), f"{block_prefix}.headers", maximum_items=8)
                rows = block.get("rows")
                _require(isinstance(rows, list) and 1 <= len(rows) <= 20,
                         f"{block_prefix}.rows 1–20 qator bo‘lishi kerak.")
                clean_rows = []
                for row_index, row in enumerate(rows):
                    _require(isinstance(row, list) and len(row) == len(headers),
                             f"{block_prefix}.rows[{row_index}] ustunlar soni headers bilan teng bo‘lishi kerak.")
                    clean_rows.append([
                        _text(cell, f"{block_prefix}.rows[{row_index}][{col}]", maximum=500)
                        for col, cell in enumerate(row)
                    ])
                normalized_blocks.append({"type": "table", "headers": headers, "rows": clean_rows})

        gamma_layout = slide.get("layout_type")
        if gamma_layout is not None:
            _require(isinstance(gamma_layout, str) and gamma_layout in {
                "hero_title", "split_image_text", "bento_grid", "big_stats",
                "comparison_columns", "timeline_steps", "key_takeaway_quote",
            }, f"{prefix}.layout_type qo‘llab-quvvatlanmaydi.")
        intent_from_layout = {
            "split_image_text": "image",
            "big_stats": "chart",
            "comparison_columns": "comparison",
            "timeline_steps": "timeline",
        }.get(gamma_layout, "none")
        visual_intent = slide.get("visual_intent", intent_from_layout)
        _require(isinstance(visual_intent, str) and visual_intent in VISUAL_INTENTS, f"{prefix}.visual_intent noto‘g‘ri.")
        visual_data = _normalize_visual_data(
            visual_intent, slide.get("visual_data"), f"{prefix}.visual_data"
        )
        cards = _normalize_gamma_cards(slide.get("cards"), f"{prefix}.cards")
        image_query = slide.get("image_query")
        if image_query is not None:
            image_query = _text(image_query, f"{prefix}.image_query", maximum=100)
            words = image_query.split()
            _require(2 <= len(words) <= 4 and all(re.fullmatch(r"[A-Za-z-]+", word) for word in words),
                     f"{prefix}.image_query inglizcha 2–4 so‘z bo‘lishi kerak.")
        if gamma_layout in {"hero_title", "split_image_text"}:
            _require(bool(image_query),
                     f"{prefix}.image_query muqova va split_image_text layoutlari uchun majburiy.")
        if gamma_layout == "bento_grid":
            _require(3 <= len(cards) <= 4,
                     f"{prefix}.bento_grid 3–4 ta cards kartochkasini talab qiladi.")
        if gamma_layout == "big_stats":
            values = (visual_data or {}).get("values", [])
            _require(len(values) == 3, f"{prefix}.big_stats aynan 3 ta statistik qiymat talab qiladi.")
        if gamma_layout == "timeline_steps":
            steps = (visual_data or {}).get("steps") or (visual_data or {}).get("events") or []
            _require(3 <= len(steps) <= 4,
                     f"{prefix}.timeline_steps 3–4 ta bosqich talab qiladi.")
        if gamma_layout == "split_image_text":
            bullet_count = sum(
                len(block.get("items", []))
                for block in normalized_blocks
                if isinstance(block, dict) and block.get("type") == "bullets"
            )
            _require(len(cards) == 3 or bullet_count == 3,
                     f"{prefix}.split_image_text aynan 3 ta ixcham fikr bloki talab qiladi.")

        layout_intent = slide.get("layout_intent")
        if layout_intent is None and gamma_layout:
            layout_intent = {"semantic_archetype": gamma_layout}
        _require(isinstance(layout_intent, dict), f"{prefix}.layout_intent obyekt bo‘lishi kerak.")
        archetype = layout_intent.get("semantic_archetype")
        _require(isinstance(archetype, str),
                 f"{prefix}.layout_intent.semantic_archetype matn bo'lishi kerak.")
        requested_archetype = archetype
        archetype = GAMMA_LAYOUT_MAP.get(archetype, archetype)
        _require(archetype in LAYOUT_ARCHETYPES,
                 f"{prefix}.layout_intent.semantic_archetype qo'llab-quvvatlanmaydi: {requested_archetype!r}.")
        required_intent = GAMMA_LAYOUT_REQUIRED_INTENT.get(requested_archetype)
        if required_intent:
            _require(visual_intent == required_intent,
                     f"{prefix}: {requested_archetype} uchun visual_intent='{required_intent}' bo'lishi kerak.")
        layout_id = layout_intent.get("layout_id")
        if layout_id is not None:
            layout_id = _text(layout_id, f"{prefix}.layout_intent.layout_id", maximum=100)
            _require(
                re.fullmatch(
                    r"(?:academic-blue|business-pro|minimalist-light|tech-cyan|emerald-edu|royal-indigo):"
                    + re.escape(archetype) + r":v1",
                    layout_id,
                ) is not None,
                f"{prefix}.layout_intent.layout_id noma'lum yoki archetype bilan mos emas.",
            )

        notes = slide.get("speaker_notes", "")
        _require(isinstance(notes, str), f"{prefix}.speaker_notes matn bo‘lishi kerak.")
        _require(len(notes) <= 5000, f"{prefix}.speaker_notes 5000 belgidan oshmasligi kerak.")

        normalized_slides.append({
            "slide_id": slide_id,
            "role": role,
            "title": slide_title,
            "key_message": key_message,
            "body_blocks": normalized_blocks,
            "visual_intent": visual_intent,
            "visual_data": visual_data if visual_data else None,
            "layout_intent": {
                "semantic_archetype": archetype,
                **({"layout_id": layout_id} if layout_id else {}),
            },
            **({"layout_type": gamma_layout} if gamma_layout else {}),
            **({"cards": cards} if cards else {}),
            **({"image_query": image_query} if image_query else {}),
            "speaker_notes": notes.strip(),
        })

    fixed_roles = {
        0: "cover",
        1: "agenda",
        2: "introduction",
        slide_count - 3: "conclusion",
        slide_count - 2: "references",
        slide_count - 1: "thanks",
    }
    for position, required_role in fixed_roles.items():
        actual_role = normalized_slides[position]["role"]
        _require(actual_role == required_role,
                 f"{position + 1}-slayd roli '{required_role}' bo‘lishi kerak; '{actual_role}' berildi.")

    sources = payload.get("sources", [])
    _require(isinstance(sources, list) and len(sources) <= 40,
             "sources 0–40 ta manbadan iborat bo‘lishi kerak.")
    normalized_sources = []
    seen_urls: set[str] = set()
    for index, source in enumerate(sources):
        prefix = f"sources[{index}]"
        _require(isinstance(source, dict), f"{prefix} obyekt bo‘lishi kerak.")
        source_title = _text(source.get("title"), f"{prefix}.title", maximum=300)
        raw_url = _text(source.get("url"), f"{prefix}.url", maximum=2048)
        parsed = urlparse(raw_url)
        _require(parsed.scheme in {"http", "https"} and bool(parsed.netloc),
                 f"{prefix}.url haqiqiy HTTP(S) manzil bo‘lishi kerak.")
        _require(raw_url not in seen_urls, f"Takroriy manba URL: {raw_url}")
        seen_urls.add(raw_url)
        item = {"title": source_title, "url": raw_url}
        for optional in ("publisher", "published_at", "accessed_at"):
            value = source.get(optional)
            if value is not None:
                item[optional] = _text(value, f"{prefix}.{optional}", maximum=200)
        normalized_sources.append(item)

    return {
        "schema_version": SCHEMA_VERSION,
        "language": LANGUAGE,
        "topic": topic,
        "slide_count": slide_count,
        "title": title,
        "audience_level": audience,
        "slides": normalized_slides,
        "sources": normalized_sources,
    }
