"""Validated, provider-neutral contract for AI-generated presentations.

The contract deliberately uses the Python standard library so it can be imported
without adding a runtime dependency. It validates data; it never renders HTML/PPTX.
"""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

SCHEMA_VERSION = "1.0"
LANGUAGE = "uz-Latn"
MIN_SLIDES = 10
MAX_SLIDES = 25

SLIDE_ROLES = frozenset({
    "cover", "agenda", "introduction", "concept", "process",
    "comparison", "statistic", "case_study", "conclusion",
    "references", "thanks",
})
VISUAL_INTENTS = frozenset({
    "image", "chart", "table", "timeline", "diagram", "comparison", "none",
})
LAYOUT_ARCHETYPES = frozenset({
    "title", "title_body", "two_column", "image_text", "full_image",
    "quote", "bullets", "comparison", "process", "timeline",
    "chart", "table", "diagram", "section", "closing",
})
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

        visual_intent = slide.get("visual_intent", "none")
        _require(isinstance(visual_intent, str) and visual_intent in VISUAL_INTENTS, f"{prefix}.visual_intent noto‘g‘ri.")
        visual_data = slide.get("visual_data")
        _require(visual_data is None or isinstance(visual_data, dict),
                 f"{prefix}.visual_data obyekt yoki null bo‘lishi kerak.")
        if visual_intent == "none":
            _require(not visual_data, f"{prefix}: visual_intent='none' bo‘lsa visual_data bo‘sh bo‘lishi kerak.")
        elif visual_intent in {"image", "chart", "table", "diagram", "timeline", "comparison"}:
            _require(bool(visual_data), f"{prefix}: {visual_intent} uchun visual_data majburiy.")

        layout_intent = slide.get("layout_intent")
        _require(isinstance(layout_intent, dict), f"{prefix}.layout_intent obyekt bo‘lishi kerak.")
        archetype = layout_intent.get("semantic_archetype")
        _require(isinstance(archetype, str) and archetype in LAYOUT_ARCHETYPES,
                 f"{prefix}.layout_intent.semantic_archetype katalogdagi ruxsat etilgan archetype emas.")
        layout_id = layout_intent.get("layout_id")
        if layout_id is not None:
            layout_id = _text(layout_id, f"{prefix}.layout_intent.layout_id", maximum=100)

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
