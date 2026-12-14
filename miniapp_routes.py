"""Secure Flask routes for the Tez Slayd Telegram Mini App."""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
import hashlib
import hmac
import json
import logging
import re
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from html import escape as html_escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl

from aiogram.types import BufferedInputFile
from flask import Response, jsonify, request, send_from_directory

import main_bot
from src.billing import wallet
from src.jobs import queue as generation_queue
from src.templates import catalog as template_catalog
from src.templates import builtin as builtin_templates
from design_system.themes import THEMES as DESIGN_THEMES

log = logging.getLogger("tez-slayd.miniapp")
ROOT = Path(__file__).resolve().parent
DESIGN_ROOT = ROOT / "New dizayn" / "src"
MAX_INIT_DATA_AGE = 24 * 60 * 60
SLIDE_MIN, SLIDE_MAX = 10, 30
BASE_PRICE_UZS, EXTRA_SLIDE_UZS = 0, 0
TEMPLATES = {
    template_id: metadata["display_name"]
    for template_id, metadata in builtin_templates._THEMES.items()
}
TEMPLATES.update({theme_id: theme.name for theme_id, theme in DESIGN_THEMES.items()})
TEMPLATE_ACCENTS = {
    template_id: builtin_templates.get_theme(template_id)["accent"]
    for template_id in builtin_templates._THEMES
}
TEMPLATE_ACCENTS.update({theme_id: theme.accent_primary.lstrip("#") for theme_id, theme in DESIGN_THEMES.items()})


def _verify_init_data(raw: str) -> dict:
    if not raw or len(raw) > 16_384:
        raise ValueError("Telegram sessiyasi topilmadi. Mini App'ni bot ichidan oching.")
    pairs = dict(parse_qsl(raw, keep_blank_values=True, strict_parsing=True))
    supplied_hash = pairs.pop("hash", "")
    # For bot-token HMAC validation Telegram requires every field except `hash`.
    # The optional `signature` field is excluded only by the separate Ed25519
    # third-party validation algorithm, not by this bot-owned validation.
    if not supplied_hash:
        raise ValueError("Telegram imzosi mavjud emas.")
    try:
        auth_date = int(pairs.get("auth_date", ""))
    except (TypeError, ValueError) as exc:
        raise ValueError("Telegram sessiyasi noto‘g‘ri.") from exc
    now = int(time.time())
    if auth_date > now + 60 or now - auth_date > MAX_INIT_DATA_AGE:
        raise ValueError("Telegram sessiyasi eskirgan. Mini App'ni qayta oching.")
    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(pairs.items())
    )
    secret_key = hmac.new(
        b"WebAppData", main_bot.settings.bot_token.encode("utf-8"), hashlib.sha256
    ).digest()
    calculated_hash = hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(calculated_hash, supplied_hash):
        log.warning(
            "initData HMAC mismatch: keys=%s auth_date=%s",
            sorted(pairs.keys()),
            auth_date,
        )
        raise ValueError("Telegram sessiyasi tasdiqlanmadi.")
    try:
        user = json.loads(pairs["user"])
    except (KeyError, json.JSONDecodeError) as exc:
        raise ValueError("Telegram foydalanuvchi ma’lumoti topilmadi.") from exc
    if not isinstance(user, dict) or not isinstance(user.get("id"), int):
        raise ValueError("Telegram foydalanuvchisi noto‘g‘ri.")
    return {"user": user, "auth_date": auth_date}


def _authenticated_user() -> dict:
    return _verify_init_data(request.headers.get("X-Telegram-Init-Data", ""))["user"]


@contextmanager
def _db_connection():
    """Open one SQLite connection per request scope and always close it.

    sqlite3.Connection.__exit__ commits/rolls back but does not close the
    connection. Wrapping it here prevents leaked handles and WAL/SHM files.
    """
    database_path = main_bot.settings.resolved_database_path()
    database_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(database_path, timeout=20)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def _ensure_orders_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS miniapp_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER NOT NULL,
            topic TEXT NOT NULL,
            slide_count INTEGER NOT NULL,
            template_id TEXT NOT NULL,
            template_name TEXT NOT NULL,
            amount_uzs INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued',
            error_message TEXT,
            file_name TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            finished_at TEXT,
            progress INTEGER NOT NULL DEFAULT 0,
            progress_stage TEXT NOT NULL DEFAULT 'Navbatga olindi'
        )
    """)
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(miniapp_orders)")}
    if "progress" not in columns:
        conn.execute("ALTER TABLE miniapp_orders ADD COLUMN progress INTEGER NOT NULL DEFAULT 0")
    if "progress_stage" not in columns:
        conn.execute("ALTER TABLE miniapp_orders ADD COLUMN progress_stage TEXT NOT NULL DEFAULT 'Navbatga olindi'")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_miniapp_orders_user "
        "ON miniapp_orders(telegram_id, id DESC)"
    )
    conn.execute("""
        CREATE TABLE IF NOT EXISTS miniapp_order_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER NOT NULL,
            idempotency_key TEXT NOT NULL,
            request_fingerprint TEXT NOT NULL,
            order_id INTEGER NOT NULL UNIQUE,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(telegram_id,idempotency_key)
        )
    """)




# Volatile editor cache: no project-history table or persistent user project data.
# A worker restart intentionally expires editor sessions; the original Telegram
# delivery and SQLite order ledger remain unaffected.
_ORDER_EDITOR_CACHE: dict[int, dict] = {}
_EDITOR_THEMES = frozenset(TEMPLATES)
_EDITOR_ARCHETYPES = frozenset({
    "single_focus", "two_column", "comparison", "process", "timeline",
    "data_table", "chart", "visual_story", "quote",
})
_EDITOR_INTENTS = {
    "single_focus": "content", "two_column": "comparison",
    "comparison": "comparison", "process": "process", "timeline": "timeline",
    "data_table": "table", "chart": "chart", "visual_story": "image",
    "quote": "content",
}


class _PlainTextSanitizer(HTMLParser):
    """Drop markup and active element contents; retain only plain user text."""
    _DROP_TAGS = {"script", "style", "iframe", "object", "svg", "math"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.drop_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag.casefold() in self._DROP_TAGS:
            self.drop_depth += 1

    def handle_endtag(self, tag):
        if tag.casefold() in self._DROP_TAGS and self.drop_depth:
            self.drop_depth -= 1

    def handle_data(self, data):
        if not self.drop_depth:
            self.parts.append(data)


def _sanitize_editor_text(value, field: str, *, maximum: int, required: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} matn bo'lishi kerak.")
    parser = _PlainTextSanitizer()
    parser.feed(value)
    parser.close()
    clean = "".join(parser.parts)
    clean = "".join(ch for ch in clean if ch in "\\n\\t" or ord(ch) >= 32).strip()
    if len(clean) > maximum or (required and not clean):
        raise ValueError(f"{field} bo'sh bo'lmasligi va {maximum} belgidan oshmasligi kerak.")
    return clean


def _editor_word_count(slide: dict) -> int:
    values = [slide.get("title", ""), slide.get("subtitle", ""), slide.get("body", ""), slide.get("quote", "")]
    values.extend(slide.get("bullets", []) if isinstance(slide.get("bullets"), list) else [])
    values.extend(slide.get("steps", []) if isinstance(slide.get("steps"), list) else [])
    values.extend(slide.get("image_alt", "").split())
    cards = slide.get("cards", [])
    if isinstance(cards, list):
        for card in cards[:4]:
            if isinstance(card, dict):
                values.extend(str(card.get(field) or "") for field in ("heading", "body", "metric_or_badge"))
    return sum(len(str(value).split()) for value in values)


def _validate_editor_state(raw_state: object, cached: dict) -> dict:
    """Strictly validate one browser revision against the cached order deck/catalog."""
    from src.templates import builtin
    from universal_layout_engine import ARCHETYPES

    if not isinstance(raw_state, dict):
        raise ValueError("Editor state JSON obyekt bo'lishi kerak.")
    if raw_state.get("base_revision") != cached["base_revision"]:
        raise ValueError("Preview revision eskirgan. Taqdimotni qayta oching.")
    revision = raw_state.get("revision")
    if type(revision) is not int or not 1 <= revision <= 10000:
        raise ValueError("Editor revision noto'g'ri.")
    theme_id = raw_state.get("theme_id")
    if theme_id not in _EDITOR_THEMES:
        raise ValueError("Noma'lum theme_id.")
    slides = raw_state.get("slides")
    original = cached["slides"]
    if not isinstance(slides, list) or len(slides) != len(original) or not 10 <= len(slides) <= 30:
        raise ValueError("Slaydlar soni buyurtmadagi 10–30 qiymat bilan teng bo'lishi kerak.")
    catalog_theme = theme_id if theme_id in builtin._THEMES or builtin.is_presenton_template(theme_id) else "minimalist-light"
    manifest = builtin.build_manifest(catalog_theme)
    catalog_by_archetype = {item["archetype"]: item for item in manifest["layout_catalog"]}
    normalized = []
    for index, (raw, source) in enumerate(zip(slides, original), start=1):
        if not isinstance(raw, dict):
            raise ValueError(f"{index}-slayd noto'g'ri obyekt.")
        archetype = raw.get("selected_archetype")
        if not isinstance(archetype, str) or archetype not in ARCHETYPES or archetype not in catalog_by_archetype:
            raise ValueError(f"{index}-slayd layout qo'llab-quvvatlanmaydi.")
        layout_id = raw.get("layout_id")
        expected_layout_id = catalog_by_archetype[archetype]["layout_id"]
        if layout_id != expected_layout_id:
            raise ValueError(f"{index}-slayd layout_id theme/archetype bilan mos emas.")
        role = source.get("role", "content")
        fixed = {"title": "title", "agenda": "agenda", "introduction": "introduction",
                 "conclusion": "conclusion", "references": "references", "thanks": "thanks"}
        if role in fixed and archetype != fixed[role]:
            raise ValueError(f"{index}-slaydning strukturaviy layout'ini almashtirib bo'lmaydi.")
        if role not in fixed and archetype not in _EDITOR_ARCHETYPES:
            raise ValueError(f"{index}-slayd uchun bu layout tahrirlashda ruxsat etilmagan.")
        item = {key: value for key, value in source.items() if key not in {"layout_plan", "layout_type", "layout_id"}}
        item["title"] = _sanitize_editor_text(raw.get("title", source.get("title", "")), f"{index}.title", maximum=180, required=True)
        for field, maximum in (("subtitle", 700), ("body", 4000), ("quote", 2000), ("attribution", 300), ("image_alt", 500)):
            if field in raw or field in source:
                item[field] = _sanitize_editor_text(raw.get(field, source.get(field, "")), f"{index}.{field}", maximum=maximum)
        bullets = raw.get("bullets", source.get("bullets", []))
        if not isinstance(bullets, list) or len(bullets) > 10:
            raise ValueError(f"{index}.bullets 0–10 ta element bo'lishi kerak.")
        item["bullets"] = [_sanitize_editor_text(v, f"{index}.bullets", maximum=500) for v in bullets]
        for field in ("steps", "events"):
            values = raw.get(field, source.get(field, []))
            if values:
                if not isinstance(values, list) or len(values) > 8:
                    raise ValueError(f"{index}.{field} 8 tadan oshmasligi kerak.")
                clean_values = []
                for value in values:
                    if isinstance(value, dict):
                        clean_values.append({k: _sanitize_editor_text(v, f"{index}.{field}.{k}", maximum=500) for k, v in value.items() if k in {"date", "title", "body"} and isinstance(v, str)})
                    else:
                        clean_values.append(_sanitize_editor_text(value, f"{index}.{field}", maximum=500))
                item[field] = clean_values
        rows = raw.get("rows", source.get("rows", []))
        if rows:
            if not isinstance(rows, list) or len(rows) > 20 or any(not isinstance(row, list) or not 1 <= len(row) <= 8 for row in rows):
                raise ValueError(f"{index}.rows jadval tuzilmasi noto'g'ri.")
            item["rows"] = [[_sanitize_editor_text(cell, f"{index}.rows", maximum=300) for cell in row] for row in rows]
        sides = raw.get("comparison_sides", source.get("comparison_sides", []))
        if sides:
            if not isinstance(sides, list) or len(sides) != 2:
                raise ValueError(f"{index}.comparison_sides aynan ikki tomondan iborat bo'lishi kerak.")
            item["comparison_sides"] = []
            for side in sides:
                if not isinstance(side, dict):
                    raise ValueError(f"{index}.comparison_sides elementi obyekt bo'lishi kerak.")
                clean_side = {
                    key: _sanitize_editor_text(side.get(key, ""), f"{index}.comparison.{key}", maximum=800)
                    for key in ("title", "body", "text") if side.get(key) is not None
                }
                side_bullets = side.get("bullets", [])
                if not isinstance(side_bullets, list) or len(side_bullets) > 8:
                    raise ValueError(f"{index}.comparison.bullets noto'g'ri.")
                clean_side["bullets"] = [
                    _sanitize_editor_text(value, f"{index}.comparison.bullet", maximum=300)
                    for value in side_bullets
                ]
                item["comparison_sides"].append(clean_side)
        values = raw.get("values", source.get("values", []))
        if values:
            if not isinstance(values, list) or not 2 <= len(values) <= 8:
                raise ValueError(f"{index}.values 2–8 ta chart nuqtasi bo'lishi kerak.")
            item["values"] = []
            for value in values:
                if not isinstance(value, dict) or isinstance(value.get("value"), bool) or not isinstance(value.get("value"), (int, float)):
                    raise ValueError(f"{index}.values chart qiymati noto'g'ri.")
                item["values"].append({"label": _sanitize_editor_text(value.get("label", ""), f"{index}.chart.label", maximum=100, required=True), "value": value["value"]})
        has_comparison_sides = (
            isinstance(item.get("comparison_sides"), list)
            and len(item["comparison_sides"]) == 2
        )
        has_bento_cards = (
            archetype == "two_column"
            and isinstance(item.get("cards"), list)
            and 3 <= len(item["cards"]) <= 4
        )
        has_split_text = (
            archetype == "two_column"
            and item.get("gamma_layout_type") == "split_image_text"
            and isinstance(item.get("bullets"), list)
            and len(item["bullets"]) >= 3
        )
        if archetype in {"two_column", "comparison"} and not (
            has_comparison_sides or has_bento_cards or has_split_text
        ):
            raise ValueError(f"{index}-slayd comparison/bento layout uchun kartochka yoki ikki tomonli ma'lumot kerak.")
        if archetype in {"process", "timeline"} and not (item.get("steps") or item.get("events")):
            raise ValueError(f"{index}-slayd sequence layout uchun bosqichlar kerak.")
        if archetype == "data_table" and not item.get("rows"):
            raise ValueError(f"{index}-slayd jadval layout uchun rows kerak.")
        if archetype == "chart" and not item.get("values"):
            raise ValueError(f"{index}-slayd chart layout uchun numeric values kerak.")
        if archetype == "quote" and not item.get("quote"):
            raise ValueError(f"{index}-slayd quote layout uchun quote matni kerak.")
        if archetype == "visual_story":
            item["image_alt"] = _sanitize_editor_text(raw.get("image_alt", source.get("image_alt", "Vizual sxema")), f"{index}.image_alt", maximum=500)
            # image_url is copied only from the server-side order cache, never from client input.
        # The selected archetype is authoritative: discard competing visual
        # payloads so HTML and native PPTX cannot choose a different branch.
        visual_fields = ("comparison_sides", "steps", "events", "rows", "values",
                         "image_alt", "quote", "attribution")
        if archetype == "single_focus":
            if not item.get("body"):
                fragments = []
                if item.get("comparison_sides"):
                    fragments.extend(
                        ": ".join(str(side.get(k, "")) for k in ("title", "body") if side.get(k))
                        for side in item["comparison_sides"] if isinstance(side, dict)
                    )
                if item.get("steps") or item.get("events"):
                    fragments.extend(
                        " — ".join(str(value.get(k, "")) for k in ("title", "body") if value.get(k))
                        if isinstance(value, dict) else str(value)
                        for value in (item.get("steps") or item.get("events") or [])
                    )
                if item.get("values"):
                    fragments.extend(f"{value['label']}: {value['value']}" for value in item["values"])
                if item.get("rows"):
                    fragments.extend(" | ".join(map(str, row)) for row in item["rows"])
                if item.get("quote"):
                    fragments.append(item["quote"])
                if item.get("image_alt"):
                    fragments.append(item["image_alt"])
                item["body"] = "\\n".join(fragment for fragment in fragments if fragment)[:4000]
            for field in visual_fields:
                item.pop(field, None)
        else:
            keep = {
                "two_column": {"comparison_sides"}, "comparison": {"comparison_sides"},
                "process": {"steps", "events"}, "timeline": {"steps", "events"},
                "data_table": {"rows"}, "chart": {"values"},
                "visual_story": {"image_alt"}, "quote": {"quote", "attribution"},
            }.get(archetype, set())
            for field in visual_fields:
                if field not in keep:
                    item.pop(field, None)
        item["role"] = role if role in fixed else "content"
        # Theme changes update the normalized slide contract before native export.
        item["theme_id"] = theme_id
        item["revision"] = revision
        item["intent"] = _EDITOR_INTENTS.get(archetype, "content")
        item["selected_archetype"] = archetype
        item["layout_type"] = archetype
        item["layout_id"] = layout_id
        item["layout_plan"] = {"selected_archetype": archetype, "layout_id": layout_id}
        capacity = builtin._LAYOUT_CAPACITY.get(archetype)
        if capacity and _editor_word_count(item) > capacity * 1.25:
            raise ValueError(f"{index}-slayd matni layout sig'imidan oshdi; matnni qisqartiring.")
        normalized.append(item)
    return {"theme_id": theme_id, "revision": revision, "base_revision": cached["base_revision"], "slides": normalized}


def _editor_preview_html(state: dict, topic: str) -> str:
    from src.templates.builtin import build_manifest
    from src.templates.slide_renderer import render_deck_html
    plans = {"plans": [
        {"output_slide": index, "selected_archetype": slide["selected_archetype"]}
        for index, slide in enumerate(state["slides"], start=1)
    ]}
    catalog_theme = state["theme_id"] if state["theme_id"] in builtin_templates._THEMES or builtin_templates.is_presenton_template(state["theme_id"]) else "minimalist-light"
    return render_deck_html(state["slides"], theme=state["theme_id"], title=topic, layout_plan=plans, layout_catalog=build_manifest(catalog_theme)["layout_catalog"])


_ORDER_TRANSITIONS = {
    "queued": {"processing", "failed"},
    "processing": {"queued", "sent", "failed"},
}


def _ensure_order_events_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS miniapp_order_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            from_status TEXT,
            to_status TEXT NOT NULL,
            actor_telegram_id INTEGER,
            details TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_miniapp_order_events_order "
        "ON miniapp_order_events(order_id, id DESC)"
    )


def _record_order_event(
    conn: sqlite3.Connection, order_id: int, from_status: str | None,
    to_status: str, *, actor_telegram_id: int | None = None, details: str = "",
) -> None:
    _ensure_order_events_table(conn)
    conn.execute(
        """INSERT INTO miniapp_order_events
           (order_id,from_status,to_status,actor_telegram_id,details)
           VALUES(?,?,?,?,?)""",
        (order_id, from_status, to_status, actor_telegram_id, details[:300]),
    )


def _transition_order(
    conn: sqlite3.Connection, order_id: int, target_status: str, *,
    file_name: str | None = None, error_message: str | None = None,
    actor_telegram_id: int | None = None, details: str = "",
) -> str:
    """Apply one allowed order transition and append its audit event atomically."""
    _ensure_orders_table(conn)
    _ensure_order_events_table(conn)
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    row = conn.execute(
        "SELECT status FROM miniapp_orders WHERE id=?", (order_id,)
    ).fetchone()
    if row is None:
        return "not_found"
    current = str(row["status"])
    if current == target_status:
        return "unchanged"
    if target_status not in _ORDER_TRANSITIONS.get(current, set()):
        return "invalid_transition"
    terminal = target_status in {"sent", "failed"}
    cur = conn.execute(
        """UPDATE miniapp_orders
           SET status=?, file_name=COALESCE(?,file_name),
               error_message=CASE WHEN ?='queued' THEN NULL
                                  ELSE COALESCE(?,error_message) END,
               updated_at=CURRENT_TIMESTAMP,
               finished_at=CASE WHEN ? THEN CURRENT_TIMESTAMP ELSE finished_at END
           WHERE id=? AND status=?""",
        (target_status, file_name, target_status, error_message,
         int(terminal), order_id, current),
    )
    if cur.rowcount != 1:
        return "conflict"
    _record_order_event(
        conn, order_id, current, target_status,
        actor_telegram_id=actor_telegram_id, details=details,
    )
    return "updated"




def _pricing(conn: sqlite3.Connection) -> dict:
    rows = conn.execute(
        "SELECT setting_key, setting_value FROM app_settings "
        "WHERE setting_key IN ('base_price_uzs','extra_slide_uzs')"
    ).fetchall()
    values = {row["setting_key"]: int(row["setting_value"]) for row in rows}
    base_price = max(0, values.get("base_price_uzs", BASE_PRICE_UZS))
    extra_slide = max(0, values.get("extra_slide_uzs", EXTRA_SLIDE_UZS))
    configured = base_price > 0
    return {
        "base_price_uzs": base_price,
        "extra_slide_uzs": extra_slide,
        "min_slides": SLIDE_MIN,
        "max_slides": SLIDE_MAX,
        "configured": configured,
        "message": "Narxlar tayyor." if configured else "Taqdimot narxlari admin tomonidan hali sozlanmagan.",
    }

def _is_admin(conn: sqlite3.Connection, telegram_id: int) -> bool:
    if main_bot.settings.admin_id == telegram_id:
        return True
    try:
        return conn.execute(
            "SELECT 1 FROM admins WHERE telegram_id=? LIMIT 1", (telegram_id,)
        ).fetchone() is not None
    except sqlite3.Error:
        return False


def _update_order(order_id: int, status: str, *, file_name: str | None = None) -> str:
    with _db_connection() as conn:
        result = _transition_order(
            conn, order_id, status, file_name=file_name,
            details="generation_worker",
        )
        if result == "invalid_transition":
            log.warning("Rejected order status transition: order_id=%s target=%s", order_id, status)
        return result



def _set_order_progress(order_id: int, progress: int, stage: str) -> None:
    """Mirror progress to the order and queue in a short, bounded transaction."""
    value = max(0, min(100, int(progress)))
    label = str(stage or "").strip()[:120] or "Jarayonda"
    try:
        with _db_connection() as conn:
            if not conn.in_transaction:
                conn.execute("BEGIN IMMEDIATE")
            job = conn.execute(
                "SELECT id FROM generation_jobs WHERE order_id=? AND status='processing'",
                (order_id,),
            ).fetchone()
            if job:
                generation_queue.update_progress(conn, int(job["id"]), value, label)
            conn.execute(
                """UPDATE miniapp_orders
                   SET progress=MAX(progress,?),progress_stage=CASE WHEN ?>=progress THEN ? ELSE progress_stage END,
                       updated_at=CURRENT_TIMESTAMP
                   WHERE id=? AND status IN ('queued','processing','sent')""",
                (value, value, label, order_id),
            )
    except sqlite3.OperationalError as exc:
        generation_queue.record_sqlite_busy(exc)
        log.warning("Progress update deferred by SQLite contention: order_id=%s", order_id)


def _fail_and_refund(order_id: int, message: str) -> None:
    """Mark a failed order and refund its charge exactly once."""
    with _db_connection() as conn:
        wallet.ensure_wallet_schema(conn)
        _ensure_orders_table(conn)
        if not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE")
        order = conn.execute(
            "SELECT telegram_id, amount_uzs, status FROM miniapp_orders WHERE id=?",
            (order_id,),
        ).fetchone()
        if order and order["status"] in {"queued", "processing", "failed"}:
            # Queue terminal failures now synchronize the order status immediately.
            # The refund worker must still credit these already-failed rows; the
            # wallet idempotency key guarantees exactly-once posting on recovery.
            wallet.post_wallet_entry(
                conn, int(order["telegram_id"]), int(order["amount_uzs"]),
                "credit", "order_refund", "order", str(order_id),
                f"order-refund:{order_id}",
            )
            if order["status"] in {"queued", "processing"}:
                transitioned = _transition_order(
                    conn, order_id, "failed", error_message=message[:500],
                    details="generation_failed_refund",
                )
                if transitioned != "updated":
                    raise RuntimeError(f"Order refund transition failed: {transitioned}")
            else:
                conn.execute(
                    """UPDATE miniapp_orders
                       SET error_message=COALESCE(error_message,?),
                           finished_at=COALESCE(finished_at,CURRENT_TIMESTAMP),
                           updated_at=CURRENT_TIMESTAMP
                       WHERE id=? AND status='failed'""",
                    (message[:500], order_id),
                )


def _create_generation_task(
    order_id: int,
    telegram_id: int,
    topic: str,
    slide_count: int,
    template_id: str,
):
    """Build the generation coroutine with the complete, validated template arguments."""
    if template_id not in TEMPLATES:
        raise ValueError("Unknown presentation template")
    return _generate_and_deliver(
        order_id,
        telegram_id,
        topic,
        slide_count,
        template_id,
        TEMPLATES[template_id],
    )


async def _generate_and_deliver(order_id: int, telegram_id: int, topic: str,
                                slide_count: int, template_id: str, template_name: str) -> None:
    """Generate a native editable PPTX and deliver only that presentation file."""
    image_temp_dir = None
    try:
        import webhook_app
        from src.export.pptx_native import export_outline, outline_to_native_slides
        from src.services.image_fetcher import fetch_slide_images
        from src.templates.builtin import build_manifest

        bot = webhook_app._bot
        if bot is None:
            raise RuntimeError("Telegram bot runtime is not ready")
        transition = _update_order(order_id, "processing")
        if transition not in {"updated", "unchanged"}:
            raise RuntimeError(f"order_not_processable:{transition}")
        _set_order_progress(order_id, 5, "Navbatga olindi")
        outline = await main_bot.generate_outline(
            topic, slide_count,
            progress_callback=lambda value, stage: _set_order_progress(order_id, value, stage),
        )
        _set_order_progress(order_id, 70, "Matn tayyor")
        image_assets, image_temp_dir = await fetch_slide_images(
            outline.slides, main_bot.settings.pixabay_api_key, order_id,
        )
        for slide_index, asset in image_assets.items():
            slide = outline.slides[slide_index]
            slide.image_path = asset["image_path"]
            slide.image_url = asset["image_url"]
        deck = await export_outline(outline, template_id)
        _set_order_progress(order_id, 85, "Slaydlar render qilinmoqda")
        editor_slides = outline_to_native_slides(outline, theme=template_id)
        # Editor preview/export keeps the optimized image as a data URI; the
        # temporary filesystem copy is only needed while the initial PPTX builds.
        for item in editor_slides:
            item["image_path"] = ""
        # Keep temporary image files alive until all render/export work is complete.
        manifest = build_manifest(template_id)
        layout_ids = {item["archetype"]: item["layout_id"] for item in manifest["layout_catalog"]}
        for item in editor_slides:
            archetype = item.get("layout_type") or "single_focus"
            item["selected_archetype"] = archetype
            item["layout_id"] = layout_ids.get(archetype, layout_ids["single_focus"])
        base_revision = hashlib.sha256(
            json.dumps({"order_id": order_id, "slides": editor_slides}, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        _ORDER_EDITOR_CACHE[order_id] = {
            "owner": int(telegram_id), "topic": topic, "theme_id": template_id,
            "slides": editor_slides, "base_revision": base_revision,
        }
        while len(_ORDER_EDITOR_CACHE) > 50:
            _ORDER_EDITOR_CACHE.pop(next(iter(_ORDER_EDITOR_CACHE)))
        safe_topic = re.sub(r"[^A-Za-z0-9А-Яа-яЁё _-]+", "", topic).strip()[:48] or "Taqdimot"
        pptx_name = f"{safe_topic}.pptx"
        caption = (
            f"✅ <b>{html_escape(topic)}</b>\n"
            f"📊 {deck.slide_count} ta slayd tayyor!\n"
            f"🎨 Dizayn: {html_escape(template_name)}\n\n"
            "Tahrirlash mumkin bo‘lgan PowerPoint taqdimoti tayyor."
        )
        with _db_connection() as conn:
            current_order = conn.execute(
                "SELECT status FROM miniapp_orders WHERE id=?", (order_id,)
            ).fetchone()
        if current_order is None or current_order["status"] != "processing":
            raise RuntimeError("order_no_longer_processing")
        _set_order_progress(order_id, 95, "Telegramga yuklanmoqda")
        await bot.send_document(
            chat_id=telegram_id,
            document=BufferedInputFile(deck.pptx, filename=pptx_name),
            caption=caption,
            parse_mode="HTML",
        )
        delivered = _update_order(order_id, "sent", file_name=pptx_name)
        if delivered not in {"updated", "unchanged"}:
            raise RuntimeError(f"order_delivery_transition_failed:{delivered}")
        _set_order_progress(order_id, 100, "Yakunlandi")

        # Warehouse archiving is best-effort; it must not affect user delivery.
        try:
            with _db_connection() as conn:
                wallet.ensure_wallet_schema(conn)
                warehouse_row = conn.execute(
                    "SELECT setting_value FROM app_settings WHERE setting_key='warehouse_chat_id'"
                ).fetchone()
                amount_row = conn.execute(
                    "SELECT amount_uzs FROM miniapp_orders WHERE id=?", (order_id,)
                ).fetchone()
            warehouse_chat_id = str(warehouse_row["setting_value"]).strip() if warehouse_row else ""
            amount = int(amount_row["amount_uzs"]) if amount_row else 0
            if warehouse_chat_id:
                archive_caption = (
                    f"📦 <b>Buyurtma #{order_id}</b>\n"
                    f"📌 Mavzu: {html_escape(topic)}\n"
                    f"📊 Slaydlar soni: {deck.slide_count}\n"
                    f"🎨 Dizayn: {html_escape(template_name)}\n"
                    f"👤 User ID: <code>{telegram_id}</code>\n"
                    f"💰 Narx: {amount:,} so‘m"
                )
                await bot.send_document(
                    chat_id=int(warehouse_chat_id),
                    document=BufferedInputFile(deck.pptx, filename=pptx_name),
                    caption=archive_caption,
                    parse_mode="HTML",
                )
        except Exception:
            log.exception("Warehouse archive delivery failed; order remains sent: order_id=%s", order_id)
    except Exception:
        log.exception("Mini App order generation failed: order_id=%s", order_id)
        raise
    finally:
        if image_temp_dir is not None:
            image_temp_dir.cleanup()


def register_miniapp_routes(app) -> None:
    @app.get("/miniapp")
    @app.get("/miniapp/")
    def miniapp_home():
        html_path = DESIGN_ROOT / "templates" / "preview.html"
        if not html_path.is_file():
            return jsonify({"ok": False, "error": "miniapp_files_missing"}), 404
        html = html_path.read_text(encoding="utf-8")
        html = html.replace("../static/", "/miniapp/static/")
        html = html.replace("../rasm/", "/miniapp/rasm/")
        return Response(html, content_type="text/html; charset=utf-8")

    @app.get("/miniapp/static/<path:filename>")
    def miniapp_static(filename: str):
        return send_from_directory(DESIGN_ROOT / "static", filename)

    @app.get("/miniapp/rasm/<path:filename>")
    def miniapp_images(filename: str):
        return send_from_directory(DESIGN_ROOT / "rasm", filename)

    @app.get("/api/miniapp/me")
    def miniapp_me():
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        telegram_id = user["id"]
        try:
            main_bot.upsert_user(
                telegram_id=telegram_id, username=user.get("username"),
                first_name=user.get("first_name"), last_name=user.get("last_name"),
            )
            with _db_connection() as conn:
                wallet.ensure_wallet_schema(conn)
                columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
                if "balance_uzs" not in columns or "is_blocked" not in columns:
                    return jsonify({"ok": False, "error": "database_schema_incomplete"}), 503
                row = conn.execute(
                    "SELECT telegram_id, full_name, balance_uzs, is_blocked "
                    "FROM users WHERE telegram_id=?", (telegram_id,)
                ).fetchone()
                is_admin = _is_admin(conn, telegram_id)
        except sqlite3.Error:
            app.logger.exception("Mini App profile database query failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        full_name = row["full_name"] if row and row["full_name"] else " ".join(
            p for p in (user.get("first_name"), user.get("last_name")) if p
        )
        return jsonify({
            "ok": True,
            "user": {
                "id": telegram_id, "name": full_name or "Foydalanuvchi",
                "username": user.get("username"),
                "balance_uzs": int(row["balance_uzs"] or 0) if row else 0,
                "is_blocked": bool(row["is_blocked"]) if row else False,
            },
            "is_admin": is_admin,
            "admin_enabled": is_admin,
        })

    @app.get("/api/admin/me")
    def miniapp_admin_me():
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        try:
            with _db_connection() as conn:
                is_admin = _is_admin(conn, user["id"])
        except sqlite3.Error:
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        return jsonify({"ok": True, "is_admin": is_admin, "admin_enabled": is_admin})

    @app.get("/api/design-catalog")
    def miniapp_design_catalog():
        descriptions = {
            "academic-blue": ("education", "Akademik va ilmiy taqdimotlar"),
            "business-pro": ("business", "Biznes va loyiha taqdimotlari"),
            "minimalist-light": ("minimal", "Sodda va o‘qilishi oson dizayn"),
            "tech-cyan": ("tech", "Texnologiya va IT mavzulari"),
            "emerald-edu": ("education", "Tabiat va ekologiya mavzulari"),
            "royal-indigo": ("business", "Strategiya va tahliliy hisobotlar"),
        }
        try:
            with _db_connection() as conn:
                template_catalog.ensure_template_catalog_schema(conn)
                active_ids = template_catalog.active_template_ids(conn)
        except sqlite3.Error:
            app.logger.exception("Design catalog query failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        templates = []
        # Only a published/active catalog entry is ever shown, per doc 3-bosqich
        # qabul mezoni: "katalog va preview'da faqat valid/active template ko'rinadi".
        for template_id, name in TEMPLATES.items():
            if template_id not in active_ids:
                continue
            if builtin_templates.is_presenton_template(template_id):
                metadata = builtin_templates.get_presenton_metadata(template_id)
                category = str(metadata.get("category") or "presenton")
                description = template_catalog.presenton_description(
                    template_id, str(metadata.get("description") or name)
                )
            else:
                category, description = descriptions.get(template_id, ("html", name))
            item = {
                "id": template_id, "name": name, "category": category,
                "description": description, "type": "html",
                "preview_url": f"/api/design-catalog/{template_id}/preview",
                "theme_class": f"theme-{template_id}",
                "accent": TEMPLATE_ACCENTS.get(template_id, "2563EB"),
            }
            if builtin_templates.is_presenton_template(template_id):
                item["colors"] = dict(metadata.get("colors") or {})
                item["font_family"] = str(metadata.get("font_family") or "Inter")
                item["thumbnail_url"] = f"/api/design-catalog/{template_id}/thumbnail"
            templates.append(item)
        return jsonify({"ok": True, "templates": templates})

    @app.get("/api/design-catalog/<template_id>/preview")
    def miniapp_design_catalog_preview(template_id: str):
        try:
            with _db_connection() as conn:
                template_catalog.ensure_template_catalog_schema(conn)
                active_ids = template_catalog.active_template_ids(conn)
        except sqlite3.Error:
            app.logger.exception("Design catalog preview query failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        if template_id not in active_ids or template_id not in TEMPLATES:
            return jsonify({"ok": False, "error": "Dizayn topilmadi yoki faol emas."}), 404
        from src.templates.slide_renderer import render_preview_html
        return Response(render_preview_html(template_id), content_type="text/html; charset=utf-8")

    @app.get("/api/design-catalog/<template_id>/thumbnail")
    def miniapp_design_catalog_thumbnail(template_id: str):
        if not builtin_templates.is_presenton_template(template_id):
            return jsonify({"ok": False, "error": "Thumbnail topilmadi."}), 404
        try:
            with _db_connection() as conn:
                template_catalog.ensure_template_catalog_schema(conn)
                active_ids = template_catalog.active_template_ids(conn)
        except sqlite3.Error:
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        if template_id not in active_ids:
            return jsonify({"ok": False, "error": "Dizayn faol emas."}), 404
        directory = ROOT / "src" / "templates" / "presenton" / template_id / "static"
        return send_from_directory(directory, "preview.webp", mimetype="image/webp", max_age=86400)


    @app.get("/api/admin/templates")
    def miniapp_admin_list_templates():
        try:
            admin = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        try:
            with _db_connection() as conn:
                template_catalog.ensure_template_catalog_schema(conn)
                if not _is_admin(conn, admin["id"]):
                    return jsonify({"ok": False, "error": "forbidden"}), 403
                packages = template_catalog.list_packages(conn)
        except sqlite3.Error:
            app.logger.exception("Admin template listing failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        for package in packages:
            package.pop("manifest_json", None)
        return jsonify({"ok": True, "templates": packages})

    @app.post("/api/admin/templates")
    def miniapp_admin_register_template():
        try:
            admin = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        manifest = request.get_json(silent=True)
        if not isinstance(manifest, dict):
            return jsonify({"ok": False, "error": "manifest JSON tanasi majburiy."}), 400
        try:
            with _db_connection() as conn:
                template_catalog.ensure_template_catalog_schema(conn)
                if not _is_admin(conn, admin["id"]):
                    return jsonify({"ok": False, "error": "forbidden"}), 403
                conn.execute("BEGIN IMMEDIATE")
                result = template_catalog.register_package(
                    conn, manifest, ROOT, uploaded_by=int(admin["id"]),
                )
        except sqlite3.Error:
            app.logger.exception("Admin template registration failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        if not result["ok"]:
            return jsonify({"ok": False, "errors": result["errors"]}), 422
        return jsonify({"ok": True, "id": result["id"], "content_hash": result["content_hash"]}), 201

    @app.post("/api/admin/templates/<template_id>/<version>/publish")
    def miniapp_admin_publish_template(template_id: str, version: str):
        try:
            admin = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        try:
            with _db_connection() as conn:
                template_catalog.ensure_template_catalog_schema(conn)
                if not _is_admin(conn, admin["id"]):
                    return jsonify({"ok": False, "error": "forbidden"}), 403
                conn.execute("BEGIN IMMEDIATE")
                result = template_catalog.publish_package(
                    conn, template_id, version, admin_id=int(admin["id"])
                )
        except sqlite3.Error:
            app.logger.exception("Admin template publish failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        if not result["ok"]:
            return jsonify(result), 404
        return jsonify(result)

    @app.post("/api/admin/templates/<template_id>/<version>/unpublish")
    def miniapp_admin_unpublish_template(template_id: str, version: str):
        try:
            admin = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        try:
            with _db_connection() as conn:
                template_catalog.ensure_template_catalog_schema(conn)
                if not _is_admin(conn, admin["id"]):
                    return jsonify({"ok": False, "error": "forbidden"}), 403
                conn.execute("BEGIN IMMEDIATE")
                result = template_catalog.unpublish_package(
                    conn, template_id, version, admin_id=int(admin["id"])
                )
        except sqlite3.Error:
            app.logger.exception("Admin template unpublish failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        if not result["ok"]:
            return jsonify(result), 404
        return jsonify(result)

    @app.get("/api/miniapp/config")
    def miniapp_config():
        try:
            with _db_connection() as conn:
                wallet.ensure_wallet_schema(conn)
                template_catalog.ensure_template_catalog_schema(conn)
                active_ids = template_catalog.active_template_ids(conn)
                pricing = _pricing(conn)
        except sqlite3.Error:
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        templates = []
        for key, value in TEMPLATES.items():
            if key not in active_ids:
                continue
            item = {"id": key, "name": value, "type": "html"}
            if builtin_templates.is_presenton_template(key):
                metadata = builtin_templates.get_presenton_metadata(key)
                item["description"] = template_catalog.presenton_description(
                    key, str(metadata.get("description") or value)
                )
                item["thumbnail_url"] = f"/api/design-catalog/{key}/thumbnail"
                item["theme_class"] = f"theme-{key}"
                item["accent"] = TEMPLATE_ACCENTS[key]
            templates.append(item)
        return jsonify({"ok": True, "pricing": pricing, "templates": templates})

    @app.get("/api/admin/dashboard")
    def miniapp_admin_dashboard():
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        try:
            with _db_connection() as conn:
                wallet.ensure_wallet_schema(conn)
                if not _is_admin(conn, user["id"]):
                    return jsonify({"ok": False, "error": "forbidden"}), 403
                _ensure_orders_table(conn)
                stats = conn.execute(
                    """SELECT
                       COALESCE(SUM(CASE WHEN date(created_at)=date('now') AND status='sent'
                           THEN slide_count ELSE 0 END),0) AS today_slides,
                       COALESCE(SUM(CASE WHEN date(created_at)=date('now') AND status='sent'
                           THEN amount_uzs ELSE 0 END),0) AS today_revenue
                       FROM miniapp_orders"""
                ).fetchone()
                users = conn.execute(
                    "SELECT COUNT(*) AS total FROM users WHERE date(created_at)>=date('now','start of month')"
                ).fetchone()
                payments = conn.execute(
                    "SELECT COUNT(*) AS total FROM manual_payments WHERE status='pending_review'"
                ).fetchone()
                wallet_mismatches = wallet.wallet_reconciliation_report(conn)
        except sqlite3.Error:
            app.logger.exception("Admin dashboard query failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        return jsonify({"ok": True, "stats": {
            "today_slides": int(stats["today_slides"] or 0),
            "today_revenue": int(stats["today_revenue"] or 0),
            "monthly_users": int(users["total"] or 0),
            "pending_payments": int(payments["total"] or 0),
            "wallet_reconciliation_issues": len(wallet_mismatches),
        }})

    @app.get("/api/admin/wallet/reconciliation")
    def miniapp_admin_wallet_reconciliation():
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        try:
            with _db_connection() as conn:
                wallet.ensure_wallet_schema(conn)
                if not _is_admin(conn, user["id"]):
                    return jsonify({"ok": False, "error": "forbidden"}), 403
                mismatches = wallet.wallet_reconciliation_report(conn)
        except sqlite3.Error:
            app.logger.exception("Admin wallet reconciliation query failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        return jsonify({
            "ok": True,
            "count": len(mismatches),
            "mismatches": mismatches[:200],
            "truncated": len(mismatches) > 200,
            "action": "manual_review_required",
        })

    @app.get("/api/admin/orders")
    def miniapp_admin_orders():
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        status_filter = str(request.args.get("status") or "").strip()
        allowed_statuses = {"queued", "processing", "sent", "failed"}
        if status_filter and status_filter not in allowed_statuses:
            return jsonify({"ok": False, "error": "Buyurtma holati noto‘g‘ri."}), 400
        try:
            with _db_connection() as conn:
                wallet.ensure_wallet_schema(conn)
                if not _is_admin(conn, user["id"]):
                    return jsonify({"ok": False, "error": "forbidden"}), 403
                _ensure_orders_table(conn)
                generation_queue.ensure_generation_jobs(conn)
                query = """SELECT o.id,o.telegram_id,o.topic,o.slide_count,o.template_name,
                                  o.amount_uzs,o.status,o.error_message,
                                  COALESCE(g.last_error,o.error_message) AS last_error,
                                  o.file_name,o.created_at,o.updated_at,g.status AS job_status,g.locked_at AS job_locked_at,
                                  COALESCE(g.progress,o.progress,0) AS progress,
                                  COALESCE(NULLIF(g.progress_stage,''),o.progress_stage,'Navbatga olindi') AS progress_stage
                           FROM miniapp_orders o
                           LEFT JOIN generation_jobs g ON g.order_id=o.id"""
                params = ()
                if status_filter == "failed":
                    query += " WHERE (o.status='failed' OR g.status='failed')"
                elif status_filter:
                    query += " WHERE o.status=?"
                    params = (status_filter,)
                query += " ORDER BY o.id DESC LIMIT 200"
                rows = conn.execute(query, params).fetchall()
        except sqlite3.Error:
            app.logger.exception("Admin order list failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        return jsonify({"ok": True, "orders": [dict(row) for row in rows]})

    @app.post("/api/admin/orders/<int:order_id>/retry")
    def miniapp_admin_retry_order(order_id: int):
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        try:
            with _db_connection() as conn:
                wallet.ensure_wallet_schema(conn)
                if not _is_admin(conn, user["id"]):
                    return jsonify({"ok": False, "error": "forbidden"}), 403
                _ensure_orders_table(conn)
                _ensure_order_events_table(conn)
                generation_queue.ensure_generation_jobs(conn)
                if not conn.in_transaction:
                    conn.execute("BEGIN IMMEDIATE")
                order = conn.execute(
                    "SELECT id,status,error_message FROM miniapp_orders WHERE id=?", (order_id,)
                ).fetchone()
                if order is None:
                    return jsonify({"ok": False, "error": "order_not_found"}), 404
                # Failed queue rows may be retried even when the order ledger is stale.
                job = conn.execute(
                    "SELECT id,status,locked_at,attempts FROM generation_jobs WHERE order_id=?", (order_id,)
                ).fetchone()
                if job is None:
                    if str(order["status"]) != "failed" and not order["error_message"]:
                        return jsonify({"ok": False, "error": "order_not_retryable"}), 409
                    generation_queue.enqueue_generation_job(conn, order_id, {"order_id": order_id})
                else:
                    job_status = str(job["status"])
                    job_attempts = int(job["attempts"] or 0)
                    active_processing = (
                        job_status == "processing"
                        and 1 <= job_attempts <= 3
                        and job["locked_at"] is not None
                        and float(job["locked_at"]) >= time.time() - generation_queue.LEASE_SECONDS
                    )
                    retryable_order = str(order["status"]) == "failed"
                    if job_status == "queued" or active_processing:
                        return jsonify({
                            "ok": False,
                            "error": "generation_job_already_running",
                            "message": "Buyurtma allaqachon navbatda yoki qayta ishlanmoqda",
                        }), 409
                    stale_processing = (
                        job_status == "processing" and (
                            job["locked_at"] is None
                            or float(job["locked_at"]) < time.time() - generation_queue.LEASE_SECONDS
                        )
                    )
                    if job_status != "failed" and not stale_processing and not retryable_order:
                        return jsonify({"ok": False, "error": "generation_job_not_retryable"}), 409
                    # Fence a worker that may still be finishing an expired processing attempt.
                    reset_attempts = "attempts+1" if job_status == "processing" else "0"
                    conn.execute(
                        f"""UPDATE generation_jobs
                           SET status='queued',attempts={reset_attempts},next_run_at=?,locked_at=NULL,
                               last_error=NULL,updated_at=CURRENT_TIMESTAMP
                           WHERE id=? AND status=?""",
                        (time.time(), int(job["id"]), job_status),
                    )
                updated = conn.execute(
                    """UPDATE miniapp_orders
                       SET status='queued',error_message=NULL,finished_at=NULL,
                           progress=5,progress_stage='Navbatga olindi',
                           updated_at=CURRENT_TIMESTAMP
                       WHERE id=? AND status IN ('failed','processing','queued')""",
                    (order_id,),
                )
                if updated.rowcount != 1:
                    return jsonify({"ok": False, "error": "order_retry_conflict"}), 409
                _record_order_event(
                    conn, order_id, str(order["status"]), "queued",
                    actor_telegram_id=int(user["id"]), details="admin_retry",
                )
        except sqlite3.Error:
            app.logger.exception("Admin order retry failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        return jsonify({
            "ok": True, "order_id": order_id, "status": "queued",
            "message": "Buyurtma qayta navbatga qo‘yildi.",
        }), 202

    @app.get("/api/admin/users")
    def miniapp_admin_users():
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        query = str(request.args.get("q") or "").strip()[:100]
        try:
            with _db_connection() as conn:
                wallet.ensure_wallet_schema(conn)
                if not _is_admin(conn, user["id"]):
                    return jsonify({"ok": False, "error": "forbidden"}), 403
                if query:
                    like = f"%{query}%"
                    rows = conn.execute(
                        """SELECT telegram_id, username, first_name, last_name, full_name,
                                  balance_uzs, is_blocked, created_at
                           FROM users WHERE CAST(telegram_id AS TEXT) LIKE ?
                              OR username LIKE ? OR full_name LIKE ?
                              OR first_name LIKE ? OR last_name LIKE ?
                           ORDER BY created_at DESC LIMIT 200""",
                        (like, like, like, like, like),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """SELECT telegram_id, username, first_name, last_name, full_name,
                                  balance_uzs, is_blocked, created_at
                           FROM users ORDER BY created_at DESC LIMIT 200"""
                    ).fetchall()
        except sqlite3.Error:
            app.logger.exception("Admin user list failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        result = []
        for row in rows:
            name = row["full_name"] or " ".join(
                part for part in (row["first_name"], row["last_name"]) if part
            ) or "Foydalanuvchi"
            result.append({
                "id": int(row["telegram_id"]), "telegramId": str(row["telegram_id"]),
                "name": name, "username": f"@{row['username']}" if row["username"] else "",
                "phone": "", "joined": row["created_at"],
                "balance": int(row["balance_uzs"] or 0),
                "blocked": bool(row["is_blocked"]), "subscription": None,
            })
        return jsonify({"ok": True, "users": result})

    @app.post("/api/admin/users/<int:telegram_id>/block")
    def miniapp_admin_block_user(telegram_id: int):
        try:
            admin = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        data = request.get_json(silent=True) or {}
        blocked = data.get("blocked")
        if not isinstance(blocked, bool):
            return jsonify({"ok": False, "error": "blocked boolean bo‘lishi kerak."}), 400
        try:
            with _db_connection() as conn:
                wallet.ensure_wallet_schema(conn)
                if not conn.in_transaction:
                    conn.execute("BEGIN IMMEDIATE")
                if not _is_admin(conn, admin["id"]):
                    return jsonify({"ok": False, "error": "forbidden"}), 403
                cur = conn.execute(
                    "UPDATE users SET is_blocked=? WHERE telegram_id=?",
                    (int(blocked), telegram_id),
                )
                if cur.rowcount != 1:
                    return jsonify({"ok": False, "error": "user_not_found"}), 404
                conn.execute(
                    """INSERT INTO audit_logs
                       (actor_telegram_id,action,target_type,target_id,details,created_at)
                       VALUES (?,?,'user',?,?,?)""",
                    (admin["id"], "block" if blocked else "unblock",
                     str(telegram_id), "", datetime.now(timezone.utc).isoformat(timespec="seconds")),
                )
        except sqlite3.Error:
            app.logger.exception("Admin user block update failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        return jsonify({"ok": True, "telegram_id": telegram_id, "is_blocked": blocked})

    @app.post("/api/admin/users/<int:telegram_id>/balance")
    def miniapp_admin_adjust_balance(telegram_id: int):
        try:
            admin = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        data = request.get_json(silent=True) or {}
        amount = data.get("amount_uzs")
        direction = data.get("direction")
        reason = str(data.get("reason") or "").strip()
        if isinstance(amount, bool) or not isinstance(amount, int) or not 1 <= amount <= 2_000_000_000:
            return jsonify({"ok": False, "error": "Summa noto‘g‘ri."}), 400
        if direction not in {"credit", "debit"} or not reason:
            return jsonify({"ok": False, "error": "Amal va sabab majburiy."}), 400
        try:
            with _db_connection() as conn:
                wallet.ensure_wallet_schema(conn)
                if not conn.in_transaction:
                    conn.execute("BEGIN IMMEDIATE")
                if not _is_admin(conn, admin["id"]):
                    return jsonify({"ok": False, "error": "forbidden"}), 403
                balance = wallet.post_wallet_entry(
                    conn, telegram_id, amount, direction, "admin_adjustment",
                    "admin", str(admin["id"]),
                    f"admin-adjust:{secrets.token_urlsafe(18)}", int(admin["id"]),
                )
                conn.execute(
                    """INSERT INTO audit_logs
                       (actor_telegram_id,action,target_type,target_id,details,created_at)
                       VALUES (?,?,'user',?,?,?)""",
                    (admin["id"], direction, str(telegram_id), reason[:500],
                     datetime.now(timezone.utc).isoformat(timespec="seconds")),
                )
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        except sqlite3.Error:
            app.logger.exception("Admin balance adjustment failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        return jsonify({"ok": True, "balance_uzs": balance})

    @app.route("/api/admin/pricing", methods=["GET", "PUT"])
    def miniapp_admin_pricing():
        try:
            admin = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        try:
            with _db_connection() as conn:
                wallet.ensure_wallet_schema(conn)
                if not _is_admin(conn, admin["id"]):
                    return jsonify({"ok": False, "error": "forbidden"}), 403
                if request.method == "GET":
                    return jsonify({"ok": True, "pricing": _pricing(conn)})
                data = request.get_json(silent=True) or {}
                base = data.get("base_price_uzs")
                extra = data.get("extra_slide_uzs")
                if (isinstance(base, bool) or not isinstance(base, int) or not 1 <= base <= 10_000_000
                    or isinstance(extra, bool) or not isinstance(extra, int) or not 0 <= extra <= 1_000_000):
                    return jsonify({"ok": False, "error": "Narx qiymatlari noto‘g‘ri."}), 400
                now = datetime.now(timezone.utc).isoformat(timespec="seconds")
                conn.execute(
                    """INSERT INTO app_settings(setting_key,setting_value,updated_by,updated_at)
                       VALUES('base_price_uzs',?,?,?) ON CONFLICT(setting_key) DO UPDATE SET
                       setting_value=excluded.setting_value,updated_by=excluded.updated_by,updated_at=excluded.updated_at""",
                    (str(base), admin["id"], now),
                )
                conn.execute(
                    """INSERT INTO app_settings(setting_key,setting_value,updated_by,updated_at)
                       VALUES('extra_slide_uzs',?,?,?) ON CONFLICT(setting_key) DO UPDATE SET
                       setting_value=excluded.setting_value,updated_by=excluded.updated_by,updated_at=excluded.updated_at""",
                    (str(extra), admin["id"], now),
                )
                conn.execute(
                    """INSERT INTO audit_logs
                       (actor_telegram_id,action,target_type,target_id,details,created_at)
                       VALUES (?,'pricing_update','settings','pricing',?,?)""",
                    (admin["id"], f"base={base};extra={extra}", now),
                )
                return jsonify({"ok": True, "pricing": _pricing(conn)})
        except sqlite3.Error:
            app.logger.exception("Admin pricing update failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503

    @app.post("/api/wallet/topups")
    def miniapp_create_topup():
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        data = request.get_json(silent=True) or {}
        amount = data.get("amount_uzs")
        raw_card_number = str(getattr(main_bot.settings, "card_number", "") or "").strip()
        card_holder = str(getattr(main_bot.settings, "card_holder", "") or "").strip()
        try:
            main_bot.upsert_user(
                telegram_id=user["id"], username=user.get("username"),
                first_name=user.get("first_name"), last_name=user.get("last_name"),
            )
            with _db_connection() as conn:
                wallet.ensure_wallet_schema(conn)
                setting_rows = conn.execute(
                    "SELECT setting_key,setting_value FROM app_settings WHERE setting_key IN ('card_number','card_holder')"
                ).fetchall()
                payment_settings = {r["setting_key"]: r["setting_value"] for r in setting_rows}
                raw_card_number = str(payment_settings.get("card_number") or raw_card_number).strip()
                card_holder = str(payment_settings.get("card_holder") or card_holder).strip()
                card_number = "".join(ch for ch in raw_card_number if ch.isdigit())
                if (
                    re.fullmatch(r"[0-9\s-]+", raw_card_number) is None
                    or not 12 <= len(card_number) <= 19
                    or set(card_number) == {"0"}
                    or not 2 <= len(card_holder) <= 100
                ):
                    return jsonify({"ok": False, "error": "To‘lov rekvizitlari admin tomonidan to‘g‘ri sozlanmagan."}), 503
                if not conn.in_transaction:
                    conn.execute("BEGIN IMMEDIATE")
                account = conn.execute(
                    "SELECT is_blocked FROM users WHERE telegram_id=?", (user["id"],)
                ).fetchone()
                if not account or account["is_blocked"]:
                    return jsonify({"ok": False, "error": "Hisob faol emas."}), 403
                payment = wallet.create_topup(conn, int(user["id"]), amount)
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        except sqlite3.Error:
            app.logger.exception("Top-up request could not be created")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        return jsonify({
            "ok": True, "payment": payment,
            "card_number": card_number,
            "card_holder": card_holder,
            "receipt_url": f"https://t.me/TezSlayd_roBot?start=receipt_{payment['payment_id']}",
        }), 201

    @app.get("/api/admin/payments")
    def miniapp_admin_payments():
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        try:
            with _db_connection() as conn:
                wallet.ensure_wallet_schema(conn)
                if not _is_admin(conn, user["id"]):
                    return jsonify({"ok": False, "error": "forbidden"}), 403
                rows = conn.execute(
                    """SELECT payment_id, telegram_id, amount_uzs, status,
                              rejection_reason, created_at, expires_at
                       FROM manual_payments ORDER BY id DESC LIMIT 100"""
                ).fetchall()
        except sqlite3.Error:
            app.logger.exception("Admin payment list failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        return jsonify({"ok": True, "payments": [dict(row) for row in rows]})

    @app.get("/api/admin/payments/<payment_id>/receipt")
    def miniapp_admin_payment_receipt(payment_id: str):
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        try:
            with _db_connection() as conn:
                wallet.ensure_wallet_schema(conn)
                if not _is_admin(conn, user["id"]):
                    return jsonify({"ok": False, "error": "forbidden"}), 403
                row = conn.execute(
                    "SELECT receipt_file_id FROM manual_payments WHERE payment_id=?",
                    (payment_id,),
                ).fetchone()
            if not row or not row["receipt_file_id"]:
                return jsonify({"ok": False, "error": "receipt_not_found"}), 404
            import io
            import webhook_app
            if webhook_app._bot is None or webhook_app._loop is None:
                return jsonify({"ok": False, "error": "bot_runtime_unavailable"}), 503
            async def _download_receipt():
                file_info = await webhook_app._bot.get_file(row["receipt_file_id"])
                buffer = io.BytesIO()
                await webhook_app._bot.download_file(file_info.file_path, destination=buffer)
                return buffer.getvalue()
            future = asyncio.run_coroutine_threadsafe(_download_receipt(), webhook_app._loop)
            image_bytes = future.result(timeout=20)
        except Exception:
            app.logger.exception("Admin receipt retrieval failed")
            return jsonify({"ok": False, "error": "receipt_unavailable"}), 503
        return Response(image_bytes, content_type="image/jpeg",
                        headers={"Cache-Control": "no-store, private",
                                 "X-Content-Type-Options": "nosniff"})

    @app.post("/api/admin/payments/<payment_id>/review")
    def miniapp_admin_review_payment(payment_id: str):
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        data = request.get_json(silent=True) or {}
        action = data.get("action")
        if action not in {"approve", "reject"}:
            return jsonify({"ok": False, "error": "Noma’lum amal."}), 400
        reason = str(data.get("reason") or "").strip()
        if action == "reject" and not reason:
            return jsonify({"ok": False, "error": "Rad etish sababi majburiy."}), 400
        try:
            with _db_connection() as conn:
                wallet.ensure_wallet_schema(conn)
                if not conn.in_transaction:
                    conn.execute("BEGIN IMMEDIATE")
                if not _is_admin(conn, user["id"]):
                    return jsonify({"ok": False, "error": "forbidden"}), 403
                result = wallet.review_topup(
                    conn, payment_id, int(user["id"]), action == "approve", reason
                )
        except (sqlite3.Error, ValueError) as exc:
            app.logger.exception("Admin payment review failed")
            return jsonify({"ok": False, "error": str(exc) or "database_unavailable"}), 503
        if result["result"] == "not_found":
            return jsonify({"ok": False, "error": "payment_not_found"}), 404
        if result["result"] == "already_reviewed":
            return jsonify({"ok": False, "error": "payment_already_reviewed",
                            "status": result.get("status")}), 409
        try:
            import webhook_app
            if webhook_app._bot is not None and webhook_app._loop is not None:
                if action == "approve":
                    notice = f"Balansingiz {result['amount_uzs']:,} so‘mga to‘ldirildi."
                else:
                    notice = f"Balans to‘ldirish so‘rovingiz rad etildi. Sabab: {result['rejection_reason']}"
                asyncio.run_coroutine_threadsafe(
                    webhook_app._bot.send_message(result["telegram_id"], notice),
                    webhook_app._loop,
                ).result(timeout=10)
        except Exception:
            log.exception("Payment reviewed but user notification failed: %s", payment_id)
        return jsonify({"ok": True, "result": result["result"]})

    @app.post("/api/presentation/create")
    def miniapp_create_presentation():
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        data = request.get_json(silent=True) or {}
        topic = str(data.get("topic") or "").strip()
        template_id = str(data.get("template_id") or "academic-blue").strip()
        slide_count = data.get("slide_count")
        idempotency_key = str(data.get("idempotency_key") or "").strip()
        if len(idempotency_key) < 16 or len(idempotency_key) > 100:
            return jsonify({"ok": False, "error": "idempotency_key_invalid"}), 400
        if len(topic) < 3 or len(topic) > 900:
            return jsonify({"ok": False, "error": "Mavzu 3–900 belgi oralig‘ida bo‘lishi kerak."}), 400
        if isinstance(slide_count, bool) or not isinstance(slide_count, int) or not SLIDE_MIN <= slide_count <= SLIDE_MAX:
            return jsonify({"ok": False, "error": "Slaydlar soni 10–30 oralig‘ida bo‘lishi kerak."}), 400
        if template_id not in TEMPLATES:
            return jsonify({"ok": False, "error": "Tanlangan dizayn topilmadi."}), 400
        telegram_id = int(user["id"])
        request_fingerprint = hashlib.sha256(json.dumps(
            {"topic": topic, "slide_count": slide_count, "template_id": template_id},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")).hexdigest()
        try:
            main_bot.upsert_user(
                telegram_id=telegram_id, username=user.get("username"),
                first_name=user.get("first_name"), last_name=user.get("last_name"),
            )
            with _db_connection() as conn:
                _ensure_orders_table(conn)
                conn.execute("BEGIN IMMEDIATE")
                wallet.ensure_wallet_schema(conn)
                template_catalog.ensure_template_catalog_schema(conn)
                existing_request = conn.execute(
                    """SELECT r.request_fingerprint,o.id,o.status,o.amount_uzs
                       FROM miniapp_order_requests AS r
                       JOIN miniapp_orders AS o ON o.id=r.order_id
                       WHERE r.telegram_id=? AND r.idempotency_key=?""",
                    (telegram_id, idempotency_key),
                ).fetchone()
                if existing_request:
                    if existing_request["request_fingerprint"] != request_fingerprint:
                        return jsonify({
                            "ok": False, "error": "idempotency_key_reused",
                        }), 409
                    current_balance = conn.execute(
                        "SELECT balance_uzs FROM users WHERE telegram_id=?",
                        (telegram_id,),
                    ).fetchone()
                    return jsonify({
                        "ok": True, "order_id": int(existing_request["id"]),
                        "status": existing_request["status"],
                        "amount_uzs": int(existing_request["amount_uzs"]),
                        "balance_uzs": int(current_balance["balance_uzs"] or 0) if current_balance else 0,
                        "idempotent_replay": True,
                    }), 202
                if template_id not in template_catalog.active_template_ids(conn):
                    return jsonify({"ok": False, "error": "Tanlangan dizayn hozircha faol emas."}), 400
                pricing = _pricing(conn)
                if not pricing["configured"]:
                    return jsonify({"ok": False, "error": "Taqdimot narxlari admin tomonidan hali sozlanmagan."}), 503
                amount = pricing["base_price_uzs"] + (slide_count - SLIDE_MIN) * pricing["extra_slide_uzs"]
                account = conn.execute(
                    "SELECT balance_uzs, is_blocked FROM users WHERE telegram_id=?",
                    (telegram_id,),
                ).fetchone()
                if not account or account["is_blocked"]:
                    return jsonify({"ok": False, "error": "Hisob faol emas."}), 403
                available_balance = int(account["balance_uzs"] or 0)
                if available_balance < amount:
                    return jsonify({
                        "ok": False, "error": "Balans yetarli emas.",
                        "balance_uzs": available_balance, "required_uzs": amount,
                    }), 402
                active = conn.execute(
                    "SELECT id FROM miniapp_orders WHERE telegram_id=? "
                    "AND status IN ('queued','processing') LIMIT 1", (telegram_id,)
                ).fetchone()
                if active:
                    return jsonify({"ok": False, "error": "Avvalgi taqdimotingiz tayyorlanmoqda."}), 409
                cur = conn.execute(
                    """INSERT INTO miniapp_orders
                       (telegram_id, topic, slide_count, template_id, template_name, amount_uzs, status)
                       VALUES (?, ?, ?, ?, ?, ?, 'queued')""",
                    (telegram_id, topic, slide_count, template_id, TEMPLATES[template_id], amount),
                )
                order_id = int(cur.lastrowid)
                _record_order_event(
                    conn, order_id, None, "queued", actor_telegram_id=telegram_id,
                    details="order_created_and_debited",
                )
                new_balance = wallet.post_wallet_entry(
                    conn, telegram_id, amount, "debit", "presentation_order",
                    "order", str(order_id), f"order-debit:{order_id}",
                )
                conn.execute(
                    """INSERT INTO miniapp_order_requests
                       (telegram_id,idempotency_key,request_fingerprint,order_id)
                       VALUES(?,?,?,?)""",
                    (telegram_id, idempotency_key, request_fingerprint, order_id),
                )
                generation_queue.enqueue_generation_job(
                    conn, order_id, {"order_id": order_id}
                )
        except sqlite3.Error:
            app.logger.exception("Mini App order could not be stored")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

        return jsonify({
            "ok": True, "order_id": order_id, "status": "queued",
            "amount_uzs": amount, "balance_uzs": new_balance,
            "idempotent_replay": False,
            "message": "Buyurtma navbatga olindi. Tahrirlash mumkin bo‘lgan PPTX Telegram chatga yuboriladi.",
        }), 202

    @app.get("/api/wallet/history")
    def miniapp_wallet_history():
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        try:
            limit = min(100, max(1, int(request.args.get("limit", "30"))))
            before_id = int(request.args.get("before_id", "0") or 0)
            if before_id < 0:
                raise ValueError
        except ValueError:
            return jsonify({"ok": False, "error": "pagination_invalid"}), 400
        try:
            with _db_connection() as conn:
                wallet.ensure_wallet_schema(conn)
                query = """SELECT id,amount_uzs,direction,reason,reference_type,
                                  reference_id,created_at
                           FROM wallet_ledger WHERE telegram_id=?"""
                params: list = [int(user["id"])]
                if before_id:
                    query += " AND id<?"
                    params.append(before_id)
                query += " ORDER BY id DESC LIMIT ?"
                params.append(limit)
                rows = conn.execute(query, params).fetchall()
                account = conn.execute(
                    "SELECT balance_uzs FROM users WHERE telegram_id=?",
                    (int(user["id"]),),
                ).fetchone()
        except sqlite3.Error:
            log.exception("Mini App wallet history query failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        entries = [dict(row) for row in rows]
        return jsonify({
            "ok": True,
            "balance_uzs": int(account["balance_uzs"] or 0) if account else 0,
            "entries": entries,
            "next_before_id": entries[-1]["id"] if len(entries) == limit else None,
        })


    @app.get("/api/presentation/orders")
    def miniapp_user_orders():
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        try:
            limit = min(100, max(1, int(request.args.get("limit", "30"))))
            before_id = int(request.args.get("before_id", "0") or 0)
            if before_id < 0:
                raise ValueError
        except ValueError:
            return jsonify({"ok": False, "error": "pagination_invalid"}), 400
        try:
            with _db_connection() as conn:
                _ensure_orders_table(conn)
                query = """SELECT id,topic,slide_count,template_name,amount_uzs,
                                  status,error_message,file_name,created_at,updated_at,finished_at
                           FROM miniapp_orders WHERE telegram_id=?"""
                params: list = [int(user["id"])]
                if before_id:
                    query += " AND id<?"
                    params.append(before_id)
                query += " ORDER BY id DESC LIMIT ?"
                params.append(limit)
                rows = conn.execute(query, params).fetchall()
        except sqlite3.Error:
            log.exception("Mini App order history query failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        orders = [dict(row) for row in rows]
        return jsonify({
            "ok": True, "orders": orders,
            "next_before_id": orders[-1]["id"] if len(orders) == limit else None,
        })


    @app.get("/api/presentation/preview/<int:order_id>")
    def miniapp_presentation_preview(order_id: int):
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        with _db_connection() as conn:
            order = conn.execute(
                "SELECT id,telegram_id,status FROM miniapp_orders WHERE id=? AND telegram_id=?",
                (order_id, int(user["id"])),
            ).fetchone()
        if not order:
            return jsonify({"ok": False, "error": "order_not_found"}), 404
        cached = _ORDER_EDITOR_CACHE.get(order_id)
        if not cached or cached.get("owner") != int(user["id"]):
            return jsonify({"ok": False, "error": "preview_session_expired"}), 410
        if order["status"] != "sent":
            return jsonify({"ok": False, "error": "presentation_not_ready"}), 409
        return jsonify({
            "ok": True,
            "state": {
                "theme_id": cached["theme_id"], "revision": 1,
                "base_revision": cached["base_revision"],
                "slides": [{
                    "title": item.get("title", ""), "subtitle": item.get("subtitle", ""),
                    "body": item.get("body", ""), "bullets": item.get("bullets", []),
                    "rows": item.get("rows", []), "comparison_sides": item.get("comparison_sides", []),
                    "steps": item.get("steps", []), "events": item.get("events", []),
                    "values": item.get("values", []), "quote": item.get("quote", ""),
                    "attribution": item.get("attribution", ""), "image_alt": item.get("image_alt", ""),
                    "image_url": item.get("image_url", ""),
                    "selected_archetype": item["selected_archetype"], "layout_id": item["layout_id"],
                    "role": item.get("role", "content"),
                } for item in cached["slides"]],
            },
        })

    @app.post("/api/presentation/preview/<int:order_id>")
    def miniapp_render_editor_preview(order_id: int):
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        with _db_connection() as conn:
            order = conn.execute(
                "SELECT id,telegram_id,status FROM miniapp_orders WHERE id=? AND telegram_id=?",
                (order_id, int(user["id"])),
            ).fetchone()
        if not order:
            return jsonify({"ok": False, "error": "order_not_found"}), 404
        cached = _ORDER_EDITOR_CACHE.get(order_id)
        if not cached or cached.get("owner") != int(user["id"]):
            return jsonify({"ok": False, "error": "preview_session_expired"}), 410
        if order["status"] != "sent":
            return jsonify({"ok": False, "error": "presentation_not_ready"}), 409
        try:
            state = _validate_editor_state(request.get_json(silent=True), cached)
            html = _editor_preview_html(state, cached["topic"])
        except (ValueError, TypeError, KeyError) as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        return jsonify({"ok": True, "revision": state["revision"], "html": html})

    @app.post("/api/presentation/export/<int:order_id>")
    def miniapp_export_edited_presentation(order_id: int):
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        with _db_connection() as conn:
            order = conn.execute(
                "SELECT id,telegram_id,status,topic FROM miniapp_orders WHERE id=? AND telegram_id=?",
                (order_id, int(user["id"])),
            ).fetchone()
        if not order:
            return jsonify({"ok": False, "error": "order_not_found"}), 404
        cached = _ORDER_EDITOR_CACHE.get(order_id)
        if not cached or cached.get("owner") != int(user["id"]):
            return jsonify({"ok": False, "error": "preview_session_expired"}), 410
        if order["status"] != "sent":
            return jsonify({"ok": False, "error": "presentation_not_ready"}), 409
        try:
            state = _validate_editor_state(request.get_json(silent=True), cached)
            from src.export.pptx_native import build_editable_pptx
            pptx = build_editable_pptx(state["slides"], state["theme_id"], str(order["topic"]))
        except (ValueError, TypeError, KeyError) as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        safe_name = re.sub(r"[^A-Za-z0-9А-Яа-яЁё _-]+", "", str(order["topic"])).strip()[:48] or "Taqdimot"
        response = Response(pptx, mimetype="application/vnd.openxmlformats-officedocument.presentationml.presentation")
        response.headers["Content-Disposition"] = f'attachment; filename="{safe_name}.pptx"'
        response.headers["X-Deck-Revision"] = str(state["revision"])
        return response

    @app.get("/api/presentation/status/<int:order_id>")
    def miniapp_presentation_status(order_id: int):
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        try:
            with _db_connection() as conn:
                _ensure_orders_table(conn)
                _ensure_order_events_table(conn)
                order = conn.execute(
                    """SELECT id, status, amount_uzs, error_message, file_name, created_at,
                              updated_at, finished_at
                       FROM miniapp_orders WHERE id=? AND telegram_id=?""",
                    (order_id, user["id"]),
                ).fetchone()
                events = conn.execute(
                    """SELECT from_status,to_status,details,created_at
                       FROM miniapp_order_events
                       WHERE order_id=? ORDER BY id ASC""",
                    (order_id,),
                ).fetchall()
                balance_row = conn.execute(
                    "SELECT balance_uzs FROM users WHERE telegram_id=?", (user["id"],)
                ).fetchone()
        except sqlite3.Error:
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        if not order:
            return jsonify({"ok": False, "error": "order_not_found"}), 404
        return jsonify({
            "ok": True, "order": dict(order),
            "events": [dict(event) for event in events],
            "balance_uzs": int(balance_row["balance_uzs"] or 0) if balance_row else 0,
            "preview_available": bool(
                order["status"] == "sent"
                and _ORDER_EDITOR_CACHE.get(order_id, {}).get("owner") == int(user["id"])
            ),
        })
