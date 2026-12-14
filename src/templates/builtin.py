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

import json
import hashlib
import sqlite3
from copy import deepcopy
from pathlib import Path

from . import catalog
from design_system.themes import THEMES as DESIGN_THEMES

REPO_ROOT = Path(__file__).resolve().parents[2]

# Shared CSS assets: every built-in theme is just a `.theme-<id>` token block
# inside the same stylesheet, rendered by the same generic archetype markup.
_SHARED_ASSETS = {
    "theme_tokens_css": "New dizayn/src/static/css/slide-themes.css",
    "layout_css": "New dizayn/src/static/css/slide-renderer.css",
}

_PACKAGE_VERSION = "1.2.0"
_LICENSE = {"type": "proprietary", "holder": "Tez Slayd"}
_SOURCE = "original"

# Versioned source of truth shared by catalog, CSS and native PPTX export.
# Values intentionally preserve the six legacy native PPTX palette colors.
THEME_TOKEN_SCHEMA_VERSION = "1.0.0"
_THEME_TOKENS: dict[str, dict[str, str]] = {
    "academic-blue": {
        "bg_canvas": "1E3A8A", "bg_card": "244A9A", "bg_card_alt": "244A9A",
        "text_primary": "FFFFFF", "text_muted": "DBEAFE", "accent": "93C5FD",
        "border": "5B8CE0", "font_family": "Aptos", "radius": "14px",
    },
    "business-pro": {
        "bg_canvas": "0F172A", "bg_card": "1E293B", "bg_card_alt": "1E293B",
        "text_primary": "F8FAFC", "text_muted": "CBD5E1", "accent": "2DD4BF",
        "border": "475569", "font_family": "Aptos", "radius": "14px",
    },
    "minimalist-light": {
        "bg_canvas": "F8FAFC", "bg_card": "FFFFFF", "bg_card_alt": "FFFFFF",
        "text_primary": "0F172A", "text_muted": "475569", "accent": "2563EB",
        "border": "CBD5E1", "font_family": "Aptos", "radius": "14px",
    },
    "tech-cyan": {
        "bg_canvas": "083344", "bg_card": "164E63", "bg_card_alt": "164E63",
        "text_primary": "ECFEFF", "text_muted": "CFFAFE", "accent": "67E8F9",
        "border": "0E7490", "font_family": "Aptos", "radius": "14px",
    },
    "emerald-edu": {
        "bg_canvas": "064E3B", "bg_card": "065F46", "bg_card_alt": "065F46",
        "text_primary": "ECFDF5", "text_muted": "D1FAE5", "accent": "6EE7B7",
        "border": "10B981", "font_family": "Aptos", "radius": "14px",
    },
    "royal-indigo": {
        "bg_canvas": "312E81", "bg_card": "3730A3", "bg_card_alt": "3730A3",
        "text_primary": "EEF2FF", "text_muted": "E0E7FF", "accent": "C4B5FD",
        "border": "6366F1", "font_family": "Aptos", "radius": "14px",
    },
}

_THEME_TOKENS.update({
    theme_id: {
        "bg_canvas": theme.bg_canvas.lstrip("#"),
        "bg_card": theme.bg_card.lstrip("#"),
        "bg_card_alt": theme.bg_card_alt.lstrip("#"),
        "text_primary": theme.text_primary.lstrip("#"),
        "text_muted": theme.text_secondary.lstrip("#"),
        "accent": theme.accent_primary.lstrip("#"),
        "border": theme.border_color.lstrip("#"),
        "font_family": theme.font_body,
        "radius": theme.border_radius,
    }
    for theme_id, theme in DESIGN_THEMES.items()
})

_PRESENTON_ROOT = Path(__file__).resolve().parent / "presenton"
_REGISTRY_PATH = _PRESENTON_ROOT / "registry.json"

def _read_presenton_registry() -> dict[str, dict]:
    """Load only the compact registry; large template.json files stay on disk."""
    try:
        raw = _REGISTRY_PATH.read_text(encoding="utf-8").strip()
        # Import automation may have left an escaped newline suffix in older
        # generated registries; tolerate it while keeping the file JSON-only.
        if raw.endswith(chr(92) + "n"):
            raw = raw[:-2]
        payload = json.loads(raw)
    except FileNotFoundError:
        return {}
    templates = payload.get("templates", {}) if isinstance(payload, dict) else {}
    return templates if isinstance(templates, dict) else {}

_PRESENTON_REGISTRY = _read_presenton_registry()
PRESENTON_TEMPLATE_IDS = frozenset(_PRESENTON_REGISTRY)


def is_presenton_template(template_id: str) -> bool:
    return isinstance(template_id, str) and template_id in _PRESENTON_REGISTRY


def get_presenton_metadata(template_id: str) -> dict:
    """Return lightweight metadata without opening the full template definition."""
    if not is_presenton_template(template_id):
        raise ValueError(f"Noma’lum Presenton dizayni: {template_id!r}")
    return deepcopy(_PRESENTON_REGISTRY[template_id])


def load_presenton_template(template_id: str) -> dict:
    """Lazy-load exactly one full Presenton template when that design is selected."""
    metadata = get_presenton_metadata(template_id)
    raw_path = metadata.get("template_json")
    if not isinstance(raw_path, str):
        raise ValueError(f"{template_id} template.json yo‘li noto‘g‘ri.")
    path = (REPO_ROOT / raw_path).resolve()
    root = REPO_ROOT.resolve()
    if root not in path.parents or not path.is_file():
        raise ValueError(f"{template_id} template.json topilmadi.")
    raw = path.read_bytes()
    expected = metadata.get("template_sha256")
    if expected and hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"{template_id} template.json yaxlitligi tekshiruvdan o‘tmadi.")
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict) or data.get("id") != template_id:
        raise ValueError(f"{template_id} template.json identifikatori mos emas.")
    return data


def get_theme(theme_id: str) -> dict[str, str]:
    """Return a defensive copy of one active theme's lightweight design tokens."""
    if not isinstance(theme_id, str) or theme_id not in _THEMES:
        raise ValueError(f"Noma’lum dizayn identifikatori: {theme_id!r}")
    if is_presenton_template(theme_id):
        metadata = _PRESENTON_REGISTRY[theme_id]
        colors = metadata.get("colors") or {}
        font_family = str(metadata.get("font_family") or "Arial")
        tokens = {
            "bg_canvas": str(colors.get("background") or "#FFFFFF").lstrip("#"),
            "bg_card": str(colors.get("card") or colors.get("background") or "#FFFFFF").lstrip("#"),
            "bg_card_alt": str(colors.get("card") or colors.get("background") or "#FFFFFF").lstrip("#"),
            "text_primary": str(colors.get("background_text") or "#111827").lstrip("#"),
            "text_muted": str(colors.get("background_text") or "#4B5563").lstrip("#"),
            "accent": str(colors.get("primary") or "#2563EB").lstrip("#"),
            "border": str(colors.get("stroke") or "#CBD5E1").lstrip("#"),
            "font_family": font_family,
            "radius": "10px",
        }
        return {"schema_version": THEME_TOKEN_SCHEMA_VERSION, **tokens}
    tokens = _THEME_TOKENS.get(theme_id)
    if tokens is None:
        raise ValueError(f"'{theme_id}' uchun theme tokenlari aniqlanmagan.")
    return {"schema_version": THEME_TOKEN_SCHEMA_VERSION, **deepcopy(tokens)}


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

_THEMES.update({
    theme_id: {"display_name": theme.name, "theme_class": f"theme-{theme_id}"}
    for theme_id, theme in DESIGN_THEMES.items()
})

# Presenton registry contains only small metadata, palette and layout summaries.
# Full template.json files are opened exclusively by load_presenton_template().
_THEMES.update({
    template_id: {
        "display_name": str(metadata.get("name") or template_id.title()),
        "theme_class": f"theme-{template_id}",
    }
    for template_id, metadata in _PRESENTON_REGISTRY.items()
})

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
    manifest = {
        "template_id": template_id,
        "version": _PACKAGE_VERSION,
        "display_name": meta["display_name"],
        "license": dict(_LICENSE),
        "source": _SOURCE,
        "theme_tokens": {**get_theme(template_id), "css_class": meta["theme_class"]},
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
    if template_id in DESIGN_THEMES:
        manifest["assets"]["theme_tokens_css"] = "New dizayn/src/static/css/themes.css"
    if is_presenton_template(template_id):
        metadata = _PRESENTON_REGISTRY[template_id]
        manifest["source"] = "user-supplied Presenton template archive"
        manifest["license"] = {
            "type": "not-specified",
            "holder": "License information was not included in the supplied archive",
        }
        manifest["presenton_layouts"] = deepcopy(metadata.get("layouts") or [])
        manifest["presenton_template_path"] = metadata.get("template_json")
        manifest["presenton_template_sha256"] = metadata.get("template_sha256")
        manifest["assets"] = {
            "metadata": f"src/templates/presenton/{template_id}/metadata.json",
            "preview": f"src/templates/presenton/{template_id}/static/preview.webp",
        }
    return manifest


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
