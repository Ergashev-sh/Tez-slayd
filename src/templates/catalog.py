"""HTML/CSS template catalog: manifest schema, validation and admin lifecycle.

This module is the stage-3 "source of truth" the project's technical spec
(``YAKUNIY_TEXNIK_TOPSHIRIQ.md``, bo'lim 9 / 3-bosqich) calls for:

* a manifest JSON schema for a template *package* (theme tokens + per-layout
  semantic archetype/content-schema/repeat-policy entries + license/source),
* safe, repo-relative asset path validation (no traversal, no symlink
  escape, the file must actually exist),
* a content hash so a package's integrity/version can be verified later,
* an admin lifecycle (register -> draft, publish, unpublish/archive) backed
  by a small SQLite table, with every state change written to the shared
  ``audit_logs`` table.

Scope note: registering a package here does not execute or interpret
arbitrary uploaded code. It validates a manifest that *describes* a design
already implemented in the renderer's shared CSS (``New dizayn/src/static/css``)
and gates whether that already-reviewed template is visible/orderable. A
package whose assets do not already exist on disk is rejected -- wiring an
arbitrary third-party HTML/CSS bundle into the trusted render pipeline is
explicitly out of scope for this stage (see doc section 1.2 on template
licensing) and is left to a later, sandboxed importer.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from universal_layout_engine import ARCHETYPES

# Semantic roles the spec requires every template to cover (doc 3-bosqich,
# bullet: "cover, agenda, content variantlari, comparison, timeline/process,
# image, data/chart, conclusion, references, thanks"). A template may satisfy
# a group with any one of its members (e.g. either archetype in a pair).
REQUIRED_COVERAGE: dict[str, tuple[str, ...]] = {
    "cover": ("title",),
    "agenda": ("agenda",),
    "content": ("single_focus", "two_column", "introduction", "quote"),
    "comparison": ("comparison", "two_column"),
    "timeline_or_process": ("timeline", "process"),
    "image": ("visual_story",),
    "data_or_chart": ("data_table", "chart"),
    "conclusion": ("conclusion",),
    "references": ("references",),
    "thanks": ("thanks",),
}

TEMPLATE_ID_RE = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
_STATUSES = {"draft", "active", "archived", "rejected"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ensure_template_catalog_schema(conn: sqlite3.Connection) -> None:
    """Idempotently create the template package catalog table."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS template_packages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            template_id TEXT NOT NULL,
            version TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft'
                CHECK(status IN ('draft','active','archived','rejected')),
            display_name TEXT NOT NULL,
            license_type TEXT NOT NULL,
            license_holder TEXT NOT NULL,
            source TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            manifest_json TEXT NOT NULL,
            uploaded_by INTEGER,
            published_by INTEGER,
            published_at TEXT,
            rejection_reason TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(template_id, version)
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_template_packages_lookup "
        "ON template_packages(template_id, status)"
    )


# ---------------------------------------------------------------------------
# Manifest validation
# ---------------------------------------------------------------------------

def _is_safe_relative_asset(raw_path: Any, assets_root: Path) -> tuple[bool, Path | None]:
    """Reject absolute paths, traversal and anything resolving outside the root."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        return False, None
    if raw_path.startswith(("/", "\\")) or ":" in raw_path:
        return False, None
    parts = Path(raw_path).parts
    if not parts or any(part in ("..", "") for part in parts):
        return False, None
    try:
        root = assets_root.resolve()
        candidate = (root / raw_path).resolve()
    except (OSError, ValueError):
        return False, None
    if candidate != root and root not in candidate.parents:
        return False, None
    return True, candidate


def validate_manifest(manifest: dict, assets_root: Path) -> list[str]:
    """Return a list of human-readable problems; empty list == valid."""
    errors: list[str] = []
    if not isinstance(manifest, dict):
        return ["manifest JSON object bo'lishi kerak."]

    template_id = manifest.get("template_id")
    if not isinstance(template_id, str) or not TEMPLATE_ID_RE.match(template_id):
        errors.append("template_id noto'g'ri (kichik harf, raqam, chiziqcha).")

    version = manifest.get("version")
    if not isinstance(version, str) or not VERSION_RE.match(version):
        errors.append("version semver (masalan 1.0.0) formatida bo'lishi kerak.")

    display_name = manifest.get("display_name")
    if not isinstance(display_name, str) or not display_name.strip():
        errors.append("display_name majburiy.")

    license_info = manifest.get("license")
    if not isinstance(license_info, dict) or not str(license_info.get("type") or "").strip():
        errors.append("license.type majburiy (masalan 'proprietary' yoki 'cc-by-4.0').")
    elif not str(license_info.get("holder") or "").strip():
        errors.append("license.holder majburiy.")

    source = manifest.get("source")
    if not isinstance(source, str) or not source.strip():
        errors.append("source majburiy ('original' yoki tashqi manba nomi/havolasi).")

    theme_tokens = manifest.get("theme_tokens")
    if not isinstance(theme_tokens, dict) or not theme_tokens:
        errors.append("theme_tokens bo'sh bo'lmagan lug'at bo'lishi kerak.")

    layout_catalog = manifest.get("layout_catalog")
    covered: set[str] = set()
    if not isinstance(layout_catalog, list) or not layout_catalog:
        errors.append("layout_catalog kamida bitta yozuvdan iborat bo'lishi kerak.")
        layout_catalog = []
    seen_archetypes: dict[str, int] = {}
    for index, entry in enumerate(layout_catalog):
        label = f"layout_catalog[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{label} obyekt bo'lishi kerak.")
            continue
        archetype = entry.get("archetype")
        if not isinstance(archetype, str) or archetype not in ARCHETYPES:
            errors.append(f"{label}.archetype noma'lum ({archetype!r}).")
        else:
            covered.add(archetype)
            seen_archetypes[archetype] = seen_archetypes.get(archetype, 0) + 1
        content_schema = entry.get("content_schema")
        if not isinstance(content_schema, list) or not content_schema or not all(
            isinstance(field, str) and field for field in content_schema
        ):
            errors.append(f"{label}.content_schema bo'sh bo'lmagan satrlar ro'yxati bo'lishi kerak.")
        policy = entry.get("repeat_policy")
        if not isinstance(policy, dict):
            errors.append(f"{label}.repeat_policy obyekt bo'lishi kerak.")
        else:
            max_per_deck = policy.get("max_per_deck")
            if max_per_deck is not None and (
                isinstance(max_per_deck, bool) or not isinstance(max_per_deck, int) or max_per_deck < 1
            ):
                errors.append(f"{label}.repeat_policy.max_per_deck musbat son yoki null bo'lishi kerak.")
            min_gap = policy.get("min_gap")
            if not isinstance(min_gap, int) or isinstance(min_gap, bool) or min_gap < 0:
                errors.append(f"{label}.repeat_policy.min_gap manfiy bo'lmagan son bo'lishi kerak.")
            variant_group = policy.get("variant_group")
            if not isinstance(variant_group, str) or not variant_group.strip():
                errors.append(f"{label}.repeat_policy.variant_group majburiy.")

    for group, options in REQUIRED_COVERAGE.items():
        if not (covered & set(options)):
            fallback = manifest.get("fallbacks", {})
            if not (isinstance(fallback, dict) and str(fallback.get(group) or "").strip()):
                errors.append(
                    f"'{group}' guruhi uchun layout yo'q va fallbacks.{group} ko'rsatilmagan."
                )

    assets = manifest.get("assets")
    if not isinstance(assets, dict) or not assets:
        errors.append("assets bo'sh bo'lmagan lug'at bo'lishi kerak (nom -> fayl yo'li).")
        assets = {}
    for name, raw_path in assets.items():
        safe, resolved = _is_safe_relative_asset(raw_path, assets_root)
        if not safe:
            errors.append(f"assets.{name} xavfli yoki noto'g'ri yo'l: {raw_path!r}.")
            continue
        if not resolved.is_file():
            errors.append(f"assets.{name} fayli topilmadi: {raw_path!r}.")

    return errors


def compute_content_hash(manifest: dict, assets_root: Path) -> str:
    """Stable sha256 over the canonical manifest plus every referenced asset's bytes."""
    digest = hashlib.sha256()
    digest.update(json.dumps(manifest, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    assets = manifest.get("assets") if isinstance(manifest.get("assets"), dict) else {}
    for name in sorted(assets):
        safe, resolved = _is_safe_relative_asset(assets[name], assets_root)
        if safe and resolved.is_file():
            digest.update(name.encode("utf-8"))
            digest.update(resolved.read_bytes())
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# Admin lifecycle
# ---------------------------------------------------------------------------

def _audit(conn: sqlite3.Connection, actor_id: int | None, action: str,
           target_id: str, details: str) -> None:
    conn.execute(
        """INSERT INTO audit_logs
           (actor_telegram_id, action, target_type, target_id, details, created_at)
           VALUES (?, ?, 'template', ?, ?, ?)""",
        (actor_id or 0, action, target_id, details[:500], _utc_now()),
    )


def register_package(conn: sqlite3.Connection, manifest: dict, assets_root: Path,
                     uploaded_by: int | None = None) -> dict:
    """Validate and insert a new template package version as a 'draft'.

    Returns ``{"ok": True, "id":..., "content_hash":...}`` or
    ``{"ok": False, "errors": [...]}`` without touching the database.
    """
    errors = validate_manifest(manifest, assets_root)
    if errors:
        return {"ok": False, "errors": errors}
    template_id = manifest["template_id"]
    version = manifest["version"]
    existing = conn.execute(
        "SELECT 1 FROM template_packages WHERE template_id=? AND version=?",
        (template_id, version),
    ).fetchone()
    if existing:
        return {"ok": False, "errors": [
            f"{template_id}@{version} allaqachon ro'yxatdan o'tgan; versiyani oshiring."
        ]}
    content_hash = compute_content_hash(manifest, assets_root)
    now = _utc_now()
    license_info = manifest["license"]
    cur = conn.execute(
        """INSERT INTO template_packages
           (template_id, version, status, display_name, license_type, license_holder,
            source, content_hash, manifest_json, uploaded_by, created_at, updated_at)
           VALUES (?, ?, 'draft', ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (template_id, version, manifest["display_name"], license_info["type"],
         license_info["holder"], manifest["source"], content_hash,
         json.dumps(manifest, ensure_ascii=False), uploaded_by, now, now),
    )
    _audit(conn, uploaded_by, "register", f"{template_id}@{version}",
           f"content_hash={content_hash}")
    return {"ok": True, "id": int(cur.lastrowid), "content_hash": content_hash}


def publish_package(conn: sqlite3.Connection, template_id: str, version: str,
                    admin_id: int | None = None) -> dict:
    """Activate one package version; archives any other active version of the
    same template_id so only one version is ever live at a time."""
    row = conn.execute(
        "SELECT id, status FROM template_packages WHERE template_id=? AND version=?",
        (template_id, version),
    ).fetchone()
    if row is None:
        return {"ok": False, "error": "not_found"}
    if row["status"] == "active":
        return {"ok": True, "already_active": True}
    now = _utc_now()
    conn.execute(
        """UPDATE template_packages SET status='archived', updated_at=?
           WHERE template_id=? AND status='active'""",
        (now, template_id),
    )
    conn.execute(
        """UPDATE template_packages SET status='active', published_by=?,
           published_at=?, updated_at=? WHERE id=?""",
        (admin_id, now, now, int(row["id"])),
    )
    _audit(conn, admin_id, "publish", f"{template_id}@{version}", "")
    return {"ok": True}


def unpublish_package(conn: sqlite3.Connection, template_id: str, version: str,
                      admin_id: int | None = None) -> dict:
    now = _utc_now()
    cur = conn.execute(
        """UPDATE template_packages SET status='archived', updated_at=?
           WHERE template_id=? AND version=? AND status='active'""",
        (now, template_id, version),
    )
    if cur.rowcount != 1:
        return {"ok": False, "error": "not_active"}
    _audit(conn, admin_id, "unpublish", f"{template_id}@{version}", "")
    return {"ok": True}


def list_packages(conn: sqlite3.Connection, *, only_active: bool = False) -> list[dict]:
    query = "SELECT * FROM template_packages"
    if only_active:
        query += " WHERE status='active'"
    query += " ORDER BY template_id, version DESC"
    return [dict(row) for row in conn.execute(query).fetchall()]


def active_template_ids(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT template_id FROM template_packages WHERE status='active'"
    ).fetchall()
    return {row["template_id"] for row in rows}


def get_active_manifest(conn: sqlite3.Connection, template_id: str) -> dict | None:
    row = conn.execute(
        "SELECT manifest_json FROM template_packages WHERE template_id=? AND status='active'",
        (template_id,),
    ).fetchone()
    return json.loads(row["manifest_json"]) if row else None
