"""Builds and seeds the manifest packages for Tez Slayd's own HTML/CSS themes.

The six themes already implemented in ``New dizayn/src/static/css/slide-themes.css``
(theme tokens) plus the shared ``slide-renderer.css`` / ``slide_renderer.py``
(generic per-archetype layout, identical across every theme) are original,
in-house designs -- not imported from a third-party site -- so each manifest
records ``source: "original"`` and a proprietary, Tez Slayd-held license, per
doc section 1.2 ("Har bir template uchun source/license qaydi saqlanadi").

``seed_builtin_templates`` registers one manifest package per theme and
publishes it, idempotently: re-running it (e.g. on every app start) neither
duplicates rows nor re-publishes an already-active version.
"""
from __future__ import annotations

import sqlite3
from copy import deepcopy
from pathlib import Path

from . import catalog

REPO_ROOT = Path(__file__).resolve().parents[2]

# Shared CSS assets: every built-in theme is just a `.theme-<id>` token block
# inside the same stylesheet, rendered by the same generic archetype markup.
_SHARED_ASSETS = {
    "theme_tokens_css": "New dizayn/src/static/css/slide-themes.css",
    "layout_css": "New dizayn/src/static/css/slide-renderer.css",
}

_PACKAGE_VERSION = "1.1.0"
_LICENSE = {"type": "proprietary", "holder": "Tez Slayd"}
_SOURCE = "original"

_THEMES: dict[str, dict[str, str]] = {
    "academic-blue": {"display_name": "Akademik Ko‘k",
                       "theme_class": "theme-academic-blue"},
    "business-pro": {"display_name": "Biznes Pro",
                      "theme_class": "theme-business-pro"},
    "minimalist-light": {"display_name": "Minimalist",
                          "theme_class": "theme-minimalist-light"},
    "tech-cyan": {"display_name": "Texnologiya",
                  "theme_class": "theme-tech-cyan"},
    "emerald-edu": {"display_name": "Ekologiya va Tabiat",
                     "theme_class": "theme-emerald-edu"},
    "royal-indigo": {"display_name": "Strategiya Indigo",
                      "theme_class": "theme-royal-indigo"},
}

# One shared layout catalog: the renderer picks an archetype from content
# semantics alone (see universal_layout_engine.py), identically for every
# theme, so each archetype's content schema and repeat policy do not vary
# by theme. Single-use structural slots get max_per_deck=1; reusable content
# slots only forbid an immediate repeat (min_gap=1) per doc 1.3 ("aynan bir
# xil ko'rinishni ketma-ket takrorlash cheklanadi").
_ONCE = {"max_per_deck": 1, "min_gap": 0}
_REUSABLE = {"max_per_deck": None, "min_gap": 1}

_LAYOUT_CAPACITY = {
    "title": 44, "agenda": 65, "introduction": 90, "single_focus": 100,
    "two_column": 82, "comparison": 82, "process": 90, "timeline": 90,
    "data_table": 100, "chart": 65, "visual_story": 55, "quote": 60,
    "conclusion": 90, "references": 100, "thanks": 12,
}

_LAYOUT_REGIONS = {
    "title": [("title", "title", ".slide h1", 20), ("subtitle", "subtitle", ".slide-subtitle", 24)],
    "agenda": [("title", "title", ".slide h1", 15), ("items", "bullets", ".role-agenda ul", 50)],
    "introduction": [("title", "title", ".slide h1", 15), ("body", "body", ".slide-copy", 75)],
    "single_focus": [("title", "title", ".slide h1", 15), ("body", "body", ".slide-copy", 85)],
    "two_column": [("title", "title", ".slide h1", 15), ("sides", "comparison_sides", ".comparison-grid", 67)],
    "comparison": [("title", "title", ".slide h1", 15), ("sides", "comparison_sides", ".comparison-grid", 67)],
    "process": [("title", "title", ".slide h1", 15), ("steps", "steps", ".sequence-list", 75)],
    "timeline": [("title", "title", ".slide h1", 15), ("events", "events", ".sequence-list", 75)],
    "data_table": [("title", "title", ".slide h1", 15), ("table", "rows", ".table-wrap", 85)],
    "chart": [("title", "title", ".slide h1", 15), ("chart", "values", ".chart-bars", 50)],
    "visual_story": [("title", "title", ".slide h1", 15), ("image", "image_alt", ".image-placeholder", 40)],
    "quote": [("quote", "quote", ".slide-quote", 60)],
    "conclusion": [("title", "title", ".slide h1", 15), ("items", "bullets", ".slide-copy ul", 75)],
    "references": [("title", "title", ".slide h1", 15), ("items", "bullets", ".role-references ul", 85)],
    "thanks": [("title", "title", ".slide h1", 12)],
}


_LAYOUT_CATALOG = [
    {"archetype": "title", "content_schema": ["title", "subtitle"],
     "repeat_policy": {**_ONCE, "variant_group": "title"}},
    {"archetype": "agenda", "content_schema": ["title", "bullets"],
     "repeat_policy": {**_ONCE, "variant_group": "agenda"}},
    {"archetype": "introduction", "content_schema": ["title", "body"],
     "repeat_policy": {"max_per_deck": 2, "min_gap": 1, "variant_group": "introduction"}},
    {"archetype": "single_focus", "content_schema": ["title", "body"],
     "repeat_policy": {**_REUSABLE, "variant_group": "single_focus"}},
    {"archetype": "two_column", "content_schema": ["title", "comparison_sides"],
     "repeat_policy": {**_REUSABLE, "variant_group": "two_column"}},
    {"archetype": "comparison", "content_schema": ["title", "comparison_sides"],
     "repeat_policy": {**_REUSABLE, "variant_group": "comparison"}},
    {"archetype": "process", "content_schema": ["title", "steps"],
     "repeat_policy": {**_REUSABLE, "variant_group": "process"}},
    {"archetype": "timeline", "content_schema": ["title", "events"],
     "repeat_policy": {**_REUSABLE, "variant_group": "timeline"}},
    {"archetype": "data_table", "content_schema": ["title", "rows"],
     "repeat_policy": {**_REUSABLE, "variant_group": "data_table"}},
    {"archetype": "chart", "content_schema": ["title", "values"],
     "repeat_policy": {**_REUSABLE, "variant_group": "chart"}},
    {"archetype": "visual_story", "content_schema": ["title", "image_url", "image_alt"],
     "repeat_policy": {**_REUSABLE, "variant_group": "visual_story"}},
    {"archetype": "quote", "content_schema": ["quote", "attribution"],
     "repeat_policy": {**_REUSABLE, "variant_group": "quote"}},
    {"archetype": "conclusion", "content_schema": ["title", "body"],
     "repeat_policy": {**_ONCE, "variant_group": "conclusion"}},
    {"archetype": "references", "content_schema": ["title", "bullets"],
     "repeat_policy": {**_ONCE, "variant_group": "references"}},
    {"archetype": "thanks", "content_schema": ["title"],
     "repeat_policy": {**_ONCE, "variant_group": "thanks"}},
]


def build_manifest(template_id: str) -> dict:
    meta = _THEMES[template_id]
    return {
        "template_id": template_id,
        "version": _PACKAGE_VERSION,
        "display_name": meta["display_name"],
        "license": dict(_LICENSE),
        "source": _SOURCE,
        "theme_tokens": {"css_class": meta["theme_class"]},
        "layout_catalog": [
            {
                **deepcopy(entry),
                "layout_id": f"{template_id}:{entry['archetype']}:v1",
                "regions": [
                    {
                        "region_id": region_id,
                        "binding_type": binding_type,
                        "selector": selector,
                        "max_words": max_words,
                    }
                    for region_id, binding_type, selector, max_words
                    in _LAYOUT_REGIONS[entry["archetype"]]
                ],
                "capacity": {
                    "max_total_words": _LAYOUT_CAPACITY[entry["archetype"]],
                    "overflow_policy": "report",
                },
            }
            for entry in _LAYOUT_CATALOG
        ],
        "assets": dict(_SHARED_ASSETS),
    }


def seed_builtin_templates(conn: sqlite3.Connection,
                           assets_root: Path = REPO_ROOT) -> list[str]:
    """Register + publish every built-in theme. Returns any validation problems.

    Safe to call on every process start: an already-registered version is
    left untouched (not re-inserted) and an already-active version is not
    re-published.
    """
    catalog.ensure_template_catalog_schema(conn)
    problems: list[str] = []
    for template_id in _THEMES:
        manifest = build_manifest(template_id)
        existing = conn.execute(
            "SELECT status FROM template_packages WHERE template_id=? AND version=?",
            (template_id, manifest["version"]),
        ).fetchone()
        if existing is not None:
            # Respect an administrator's archived/unpublished decision across restarts.
            # Built-ins are seeded once; startup must never silently republish them.
            continue
        result = catalog.register_package(conn, manifest, assets_root, uploaded_by=None)
        if not result["ok"]:
            problems.extend(f"{template_id}: {err}" for err in result["errors"])
            continue
        catalog.publish_package(conn, template_id, manifest["version"], admin_id=None)
    return problems
