"""Secure Flask routes for the Tez Slayd Telegram Mini App."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl

from aiogram.types import BufferedInputFile
from flask import Response, jsonify, request, send_from_directory

import main_bot

log = logging.getLogger("tez-slayd.miniapp")
ROOT = Path(__file__).resolve().parent
DESIGN_ROOT = ROOT / "New dizayn" / "src"
MAX_INIT_DATA_AGE = 24 * 60 * 60
SLIDE_MIN, SLIDE_MAX = 10, 25
BASE_PRICE_UZS, EXTRA_SLIDE_UZS = 4000, 500
TEMPLATES = {
    "academic-blue": "Akademik Ko‘k",
    "business-pro": "Biznes Pro",
    "minimalist-light": "Minimalist",
    "tech-cyan": "Texnologiya",
    "emerald-edu": "Ekologiya va Tabiat",
    "royal-indigo": "Strategiya Indigo",
}
TEMPLATE_ACCENTS = {
    "academic-blue": "2563EB",
    "business-pro": "0F766E",
    "minimalist-light": "64748B",
    "tech-cyan": "06B6D4",
    "emerald-edu": "059669",
    "royal-indigo": "6366F1",
}


def _verify_init_data(raw: str) -> dict:
    if not raw or len(raw) > 16_384:
        raise ValueError("Telegram sessiyasi topilmadi. Mini App'ni bot ichidan oching.")
    pairs = dict(parse_qsl(raw, keep_blank_values=True, strict_parsing=True))
    supplied_hash = pairs.pop("hash", "")
    pairs.pop("signature", None)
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


def _db_connection():
    conn = sqlite3.connect(main_bot.settings.resolved_database_path(), timeout=20)
    conn.row_factory = sqlite3.Row
    return conn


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
            finished_at TEXT
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_miniapp_orders_user "
        "ON miniapp_orders(telegram_id, id DESC)"
    )


def _is_admin(conn: sqlite3.Connection, telegram_id: int) -> bool:
    if main_bot.settings.admin_id == telegram_id:
        return True
    try:
        return conn.execute(
            "SELECT 1 FROM admins WHERE telegram_id=? LIMIT 1", (telegram_id,)
        ).fetchone() is not None
    except sqlite3.Error:
        return False


def _update_order(order_id: int, status: str, *, file_name: str | None = None) -> None:
    with _db_connection() as conn:
        conn.execute(
            """UPDATE miniapp_orders SET status=?, file_name=COALESCE(?, file_name),
               updated_at=CURRENT_TIMESTAMP,
               finished_at=CASE WHEN ? IN ('sent','failed') THEN CURRENT_TIMESTAMP ELSE finished_at END
               WHERE id=?""",
            (status, file_name, status, order_id),
        )


def _fail_and_refund(order_id: int, message: str) -> None:
    """Mark a failed order and refund its charge exactly once."""
    with _db_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        order = conn.execute(
            "SELECT telegram_id, amount_uzs, status FROM miniapp_orders WHERE id=?",
            (order_id,),
        ).fetchone()
        if order and order["status"] not in ("failed", "sent"):
            conn.execute(
                "UPDATE users SET balance_uzs=COALESCE(balance_uzs,0)+? WHERE telegram_id=?",
                (int(order["amount_uzs"]), int(order["telegram_id"])),
            )
            conn.execute(
                """UPDATE miniapp_orders SET status='failed', error_message=?,
                   updated_at=CURRENT_TIMESTAMP, finished_at=CURRENT_TIMESTAMP WHERE id=?""",
                (message[:300], order_id),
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
    """Generate a real PPTX and deliver it to the user's Telegram chat."""
    try:
        import webhook_app
        bot = webhook_app._bot
        if bot is None:
            raise RuntimeError("Telegram bot runtime is not ready")
        _update_order(order_id, "processing")
        outline = await main_bot.generate_outline(topic, slide_count)
        loop = asyncio.get_running_loop()
        pptx = await loop.run_in_executor(
            None, lambda: main_bot.build_presentation(outline, TEMPLATE_ACCENTS[template_id])
        )
        safe_topic = re.sub(r"[^A-Za-z0-9А-Яа-яЁё _-]+", "", topic).strip()[:48] or "Taqdimot"
        filename = f"{safe_topic}.pptx"
        await bot.send_document(
            chat_id=telegram_id,
            document=BufferedInputFile(pptx.getvalue(), filename=filename),
            caption=(
                f"✅ <b>{topic}</b>\n"
                f"📊 {len(outline.slides)} ta slayd tayyor!\n"
                f"🎨 Dizayn: {template_name}\n\n"
                "Taqdimot Mini App buyurtmasi orqali yaratildi."
            ),
        )
        _update_order(order_id, "sent", file_name=filename)
    except Exception:
        log.exception("Mini App order generation failed: order_id=%s", order_id)
        _fail_and_refund(
            order_id,
            "Taqdimot yaratishda texnik xatolik yuz berdi. Mablag‘ balansga qaytarildi.",
        )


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
        bridge = '<script src="/miniapp/static/js/miniapp-bridge.js"></script>'
        html = html.replace("</body>", bridge + "\n</body>")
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
            "admin_enabled": False,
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
        return jsonify({"ok": True, "is_admin": is_admin, "admin_enabled": False})

    @app.post("/api/presentation/create")
    def miniapp_create_presentation():
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        data = request.get_json(silent=True) or {}
        topic = str(data.get("topic") or "").strip()
        template_id = str(data.get("template_id") or "academic-blue")
        slide_count = data.get("slide_count")
        if len(topic) < 3 or len(topic) > 900:
            return jsonify({"ok": False, "error": "Mavzu 3–900 belgi oralig‘ida bo‘lishi kerak."}), 400
        if isinstance(slide_count, bool) or not isinstance(slide_count, int) or not SLIDE_MIN <= slide_count <= SLIDE_MAX:
            return jsonify({"ok": False, "error": "Slaydlar soni 10–25 oralig‘ida bo‘lishi kerak."}), 400
        if template_id not in TEMPLATES:
            return jsonify({"ok": False, "error": "Tanlangan dizayn topilmadi."}), 400
        amount = BASE_PRICE_UZS + (slide_count - SLIDE_MIN) * EXTRA_SLIDE_UZS
        telegram_id = int(user["id"])
        try:
            main_bot.upsert_user(
                telegram_id=telegram_id, username=user.get("username"),
                first_name=user.get("first_name"), last_name=user.get("last_name"),
            )
            with _db_connection() as conn:
                _ensure_orders_table(conn)
                conn.execute("BEGIN IMMEDIATE")
                columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
                if "balance_uzs" not in columns or "is_blocked" not in columns:
                    return jsonify({"ok": False, "error": "database_schema_incomplete"}), 503
                account = conn.execute(
                    "SELECT balance_uzs, is_blocked FROM users WHERE telegram_id=?",
                    (telegram_id,),
                ).fetchone()
                if not account or account["is_blocked"]:
                    return jsonify({"ok": False, "error": "Hisob faol emas."}), 403
                active = conn.execute(
                    "SELECT id FROM miniapp_orders WHERE telegram_id=? "
                    "AND status IN ('queued','processing') LIMIT 1", (telegram_id,)
                ).fetchone()
                if active:
                    return jsonify({"ok": False, "error": "Avvalgi taqdimotingiz tayyorlanmoqda."}), 409
                balance = int(account["balance_uzs"] or 0)
                if balance < amount:
                    return jsonify({
                        "ok": False, "error": "Balans yetarli emas.",
                        "balance_uzs": balance, "required_uzs": amount,
                    }), 402
                conn.execute(
                    "UPDATE users SET balance_uzs=balance_uzs-? WHERE telegram_id=?",
                    (amount, telegram_id),
                )
                cur = conn.execute(
                    """INSERT INTO miniapp_orders
                       (telegram_id, topic, slide_count, template_id, template_name, amount_uzs, status)
                       VALUES (?, ?, ?, ?, ?, ?, 'queued')""",
                    (telegram_id, topic, slide_count, template_id, TEMPLATES[template_id], amount),
                )
                order_id = int(cur.lastrowid)
                new_balance = balance - amount
        except sqlite3.Error:
            app.logger.exception("Mini App order could not be stored")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503

        try:
            import webhook_app
            if webhook_app._loop is None or webhook_app._bot is None:
                raise RuntimeError("Bot runtime is not ready")
            asyncio.run_coroutine_threadsafe(
                _create_generation_task(
                    order_id, telegram_id, topic, slide_count, template_id
                ),
                webhook_app._loop,
            )
        except Exception:
            log.exception("Could not schedule Mini App order: order_id=%s", order_id)
            _fail_and_refund(order_id, "Buyurtma ishga tushmadi. Mablag‘ balansga qaytarildi.")
            return jsonify({"ok": False, "error": "Buyurtma ishga tushmadi. Mablag‘ balansga qaytarildi."}), 503

        return jsonify({
            "ok": True, "order_id": order_id, "status": "queued",
            "amount_uzs": amount, "balance_uzs": new_balance,
            "message": "Buyurtma qabul qilindi. Tayyor PPTX Telegram chatga yuboriladi.",
        }), 202

    @app.get("/api/presentation/status/<int:order_id>")
    def miniapp_presentation_status(order_id: int):
        try:
            user = _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        try:
            with _db_connection() as conn:
                _ensure_orders_table(conn)
                order = conn.execute(
                    """SELECT id, status, amount_uzs, error_message, file_name, created_at
                       FROM miniapp_orders WHERE id=? AND telegram_id=?""",
                    (order_id, user["id"]),
                ).fetchone()
                balance_row = conn.execute(
                    "SELECT balance_uzs FROM users WHERE telegram_id=?", (user["id"],)
                ).fetchone()
        except sqlite3.Error:
            return jsonify({"ok": False, "error": "database_unavailable"}), 503
        if not order:
            return jsonify({"ok": False, "error": "order_not_found"}), 404
        return jsonify({
            "ok": True, "order": dict(order),
            "balance_uzs": int(balance_row["balance_uzs"] or 0) if balance_row else 0,
        })
