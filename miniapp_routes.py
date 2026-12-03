"""Secure Flask routes for the Tez Slayd Telegram Mini App.

The existing WSGI/webhook runtime and SQLite database remain the source of truth.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
import time
from pathlib import Path
from urllib.parse import parse_qsl

from flask import Response, jsonify, request, send_from_directory

import main_bot


ROOT = Path(__file__).resolve().parent
DESIGN_ROOT = ROOT / "New dizayn" / "src"
MAX_INIT_DATA_AGE = 24 * 60 * 60


def _verify_init_data(raw: str) -> dict:
    if not raw or len(raw) > 16_384:
        raise ValueError("Telegram sessiyasi topilmadi. Mini App'ni bot ichidan oching.")

    pairs = dict(parse_qsl(raw, keep_blank_values=True, strict_parsing=True))
    supplied_hash = pairs.pop("hash", "")
    pairs.pop("signature", None)
    if not supplied_hash:
        raise ValueError("Telegram imzosi mavjud emas.")

    auth_date_raw = pairs.get("auth_date", "")
    try:
        auth_date = int(auth_date_raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("Telegram sessiyasi noto'g'ri.") from exc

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
        raise ValueError("Telegram foydalanuvchi ma'lumoti topilmadi.") from exc
    if not isinstance(user, dict) or not isinstance(user.get("id"), int):
        raise ValueError("Telegram foydalanuvchisi noto'g'ri.")
    return {"user": user, "auth_date": auth_date}


def _authenticated_user() -> dict:
    raw = request.headers.get("X-Telegram-Init-Data", "")
    return _verify_init_data(raw)["user"]


def _db_connection():
    conn = sqlite3.connect(main_bot.settings.resolved_database_path(), timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def _is_admin(conn: sqlite3.Connection, telegram_id: int) -> bool:
    if main_bot.settings.admin_id == telegram_id:
        return True
    try:
        row = conn.execute(
            "SELECT 1 FROM admins WHERE telegram_id=? LIMIT 1", (telegram_id,)
        ).fetchone()
        return row is not None
    except sqlite3.Error:
        return False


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
                telegram_id=telegram_id,
                username=user.get("username"),
                first_name=user.get("first_name"),
                last_name=user.get("last_name"),
            )
            with _db_connection() as conn:
                columns = {
                    row["name"] for row in conn.execute("PRAGMA table_info(users)")
                }
                selected = ["telegram_id", "username", "first_name", "last_name"]
                for column in ("full_name", "balance_uzs", "is_blocked"):
                    if column in columns:
                        selected.append(column)
                row = conn.execute(
                    f"SELECT {', '.join(selected)} FROM users WHERE telegram_id=?",
                    (telegram_id,),
                ).fetchone()
                is_admin = _is_admin(conn, telegram_id)
        except sqlite3.Error:
            app.logger.exception("Mini App profile database query failed")
            return jsonify({"ok": False, "error": "database_unavailable"}), 503

        profile = dict(row) if row else {}
        full_name = profile.get("full_name") or " ".join(
            part for part in (user.get("first_name"), user.get("last_name")) if part
        )
        return jsonify({
            "ok": True,
            "user": {
                "id": telegram_id,
                "name": full_name or "Foydalanuvchi",
                "username": user.get("username"),
                "balance_uzs": int(profile.get("balance_uzs") or 0),
                "is_blocked": bool(profile.get("is_blocked", 0)),
            },
            "is_admin": is_admin,
            # Admin mutations are deliberately unavailable until their real DB
            # workflows are connected; never expose the demo-only admin panel.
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
            _authenticated_user()
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 401
        return jsonify({
            "ok": False,
            "error": "Mini App buyurtma va balans yechish oqimi hali mavjud generator bilan xavfsiz ulanmagan. Hozircha botdagi /create buyrug'idan foydalaning."
        }), 501
