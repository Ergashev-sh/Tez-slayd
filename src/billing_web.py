"""Standalone website login, prepaid wallet and Click Shop API routes."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import html
import secrets
import time
import sqlite3
import uuid
from contextlib import contextmanager
from functools import wraps
from types import SimpleNamespace
from typing import Any, Iterator

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from flask import Blueprint, abort, current_app, jsonify, redirect, render_template, request, session, url_for

from src.billing import (
    MAX_TOPUP_UZS,
    MIN_TOPUP_UZS,
    _connect,
    click_complete,
    click_prepare,
    create_topup_order,
    create_presentation_order,
    get_website_orders,
    refund_website_order,
    set_website_order_status,
    get_wallet_summary,
    init_billing_schema,
)
from src.config import settings
from storage import register_user

billing_bp = Blueprint("billing", __name__)


@contextmanager
def _db_session() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def telegram_login_ready() -> bool:
    return bool(settings.bot_token and settings.telegram_bot_username and settings.app_secret_key)


def _login_state() -> str:
    value = session.get("telegram_login_state")
    if not value:
        value = secrets.token_urlsafe(32)
        session["telegram_login_state"] = value
    return value


def _csrf_token() -> str:
    token = session.get("billing_csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        session["billing_csrf"] = token
    return token


def _csrf_valid() -> bool:
    supplied = request.headers.get("X-CSRF-Token", "")
    expected = session.get("billing_csrf", "")
    return bool(supplied and expected and secrets.compare_digest(supplied, expected))


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        try:
            user_id = int(session.get("telegram_id", 0))
        except (TypeError, ValueError):
            user_id = 0
        if user_id <= 0:
            return jsonify(ok=False, error="Avval Telegram orqali tizimga kiring."), 401
        return view(*args, **kwargs)
    return wrapped


def website_admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not settings.admin_id or int(session.get("telegram_id", 0)) != settings.admin_id:
            return jsonify(ok=False, error="Administrator ruxsati talab qilinadi."), 403
        return view(*args, **kwargs)
    return wrapped


def _current_user_id() -> int:
    return int(session["telegram_id"])


@billing_bp.get("/billing")
def billing_home():
    authenticated = bool(session.get("telegram_id"))
    return render_template(
        "billing.html",
        authenticated=authenticated,
        user_name=session.get("display_name", ""),
        csrf_token=_csrf_token() if settings.app_secret_key else "",
        login_ready=telegram_login_ready(),
        login_state=_login_state() if telegram_login_ready() else "",
        bot_username=settings.telegram_bot_username,
        login_callback_url=url_for("billing.telegram_callback", state=_login_state(), _external=True, _scheme="https") if telegram_login_ready() else "",
        is_admin=bool(authenticated and settings.admin_id and int(session.get("telegram_id", 0)) == settings.admin_id),
        min_topup=MIN_TOPUP_UZS,
        max_topup=MAX_TOPUP_UZS,
        return_order_id="",
    )


@billing_bp.get("/billing/admin")
def billing_admin_home():
    if not session.get("telegram_id"):
        return redirect(url_for("billing.billing_home"))
    if not settings.admin_id or int(session.get("telegram_id", 0)) != settings.admin_id:
        abort(403)
    return render_template(
        "billing_admin.html",
        user_name=session.get("display_name", ""),
        csrf_token=_csrf_token(),
    )


@billing_bp.get("/auth/telegram/callback")
def telegram_callback():
    if not telegram_login_ready():
        abort(503)
    expected_state = session.pop("telegram_login_state", "")
    supplied_state = request.args.get("state", "")
    if not expected_state or not supplied_state or not secrets.compare_digest(expected_state, supplied_state):
        abort(403)

    data = request.args.to_dict(flat=True)
    data.pop("state", None)
    supplied_hash = data.pop("hash", "")
    try:
        auth_date = int(data.get("auth_date", "0"))
        now = int(time.time())
        telegram_id = int(data.get("id", "0"))
    except (TypeError, ValueError):
        abort(400)
    if not supplied_hash or telegram_id <= 0 or auth_date > now + 60 or now - auth_date > 86400:
        abort(403)

    check_string = "\n".join(f"{key}={value}" for key, value in sorted(data.items()))
    secret_key = hashlib.sha256(settings.bot_token.encode("utf-8")).digest()
    expected_hash = hmac.new(secret_key, check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_hash, supplied_hash.lower()):
        abort(403)

    first_name = str(data.get("first_name", "")).strip()
    last_name = str(data.get("last_name", "")).strip()
    username = str(data.get("username", "")).strip() or None
    with _db_session() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS telegram_login_replays (
                auth_hash TEXT PRIMARY KEY,
                auth_date INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute("DELETE FROM telegram_login_replays WHERE auth_date < ?", (now - 172800,))
        replay = conn.execute(
            "INSERT OR IGNORE INTO telegram_login_replays(auth_hash,auth_date) VALUES(?,?)",
            (supplied_hash.lower(), auth_date),
        )
        if replay.rowcount != 1:
            abort(403)
        register_user(
            conn,
            SimpleNamespace(
                id=telegram_id,
                username=username,
                first_name=first_name,
                last_name=last_name,
            ),
        )
        conn.execute(
            "INSERT OR IGNORE INTO wallets(telegram_id, balance_uzs) VALUES(?,0)",
            (telegram_id,),
        )

    session.clear()
    session.permanent = True
    session["telegram_id"] = telegram_id
    session["display_name"] = first_name or username or f"Foydalanuvchi {telegram_id}"
    _csrf_token()
    return redirect(url_for("billing.billing_home"))


@billing_bp.post("/auth/logout")
@login_required
def website_logout():
    if not _csrf_valid():
        return jsonify(ok=False, error="CSRF tekshiruvi bajarilmadi."), 403
    session.clear()
    return jsonify(ok=True)


@billing_bp.get("/api/wallet")
@login_required
def wallet_api():
    summary = get_wallet_summary(_current_user_id())
    return jsonify(ok=True, **summary)


@billing_bp.post("/api/wallet/topup")
@login_required
def wallet_topup_api():
    if not _csrf_valid():
        return jsonify(ok=False, error="CSRF tekshiruvi bajarilmadi."), 403
    payload = request.get_json(silent=True) or {}
    raw_amount = payload.get("amount_uzs")
    if isinstance(raw_amount, bool):
        return jsonify(ok=False, error="To'lov summasi noto'g'ri."), 400
    try:
        amount = int(raw_amount)
    except (TypeError, ValueError):
        return jsonify(ok=False, error="To'lov summasi noto'g'ri."), 400
    try:
        order_id, checkout_url = create_topup_order(_current_user_id(), amount)
    except (ValueError, RuntimeError) as exc:
        return jsonify(ok=False, error=str(exc)), 400
    return jsonify(ok=True, order_id=order_id, checkout_url=checkout_url)


@billing_bp.get("/api/orders")
@login_required
def website_orders_api():
    return jsonify(ok=True, items=get_website_orders(_current_user_id()))


@billing_bp.post("/api/orders")
@login_required
def create_website_order_api():
    if not _csrf_valid():
        return jsonify(ok=False, error="CSRF tekshiruvi bajarilmadi."), 403
    payload = request.get_json(silent=True) or {}
    try:
        slide_count = int(payload.get("slide_count", 0))
        design_type = str(payload.get("design_type", ""))
        raw_theme_code = payload.get("theme_code")
        theme_code = str(raw_theme_code) if raw_theme_code else None
        template_id = payload.get("template_id")
        if template_id in ("", None):
            template_id = None
        else:
            template_id = int(template_id)
        order = create_presentation_order(
            _current_user_id(),
            str(payload.get("topic", "")),
            slide_count,
            design_type,
            theme_code,
            template_id,
        )
    except (TypeError, ValueError) as exc:
        return jsonify(ok=False, error=str(exc)), 400

    worker = current_app.extensions.get("telegram_worker")
    if worker is None or worker.bot is None or worker.loop is None or not worker.loop.is_running():
        refund_website_order(order["id"], "Telegram bot worker tayyor emas")
        return jsonify(ok=False, error="Bot xizmati vaqtincha ishlamayapti. Mablag‘ balansga qaytarildi."), 503

    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="▶️ Taqdimotni yaratishni boshlash",
            callback_data=f"weborder:{order['id']}",
        )
    ]])
    async def notify_user():
        await worker.bot.send_message(
            chat_id=order["telegram_id"],
            text=(
                "✅ <b>Saytdagi buyurtmangiz qabul qilindi.</b>\n"
                f"🆔 Buyurtma: <code>{order['id'][:12]}</code>\n"
                f"📝 Mavzu: {html.escape(order['topic'][:300])}\n"
                f"📄 Slaydlar: {order['slide_count']} ta\n"
                f"🎨 Dizayn: {html.escape(order['template_name'])}\n"
                f"💳 Hisobdan yechildi: {order['price_uzs']:,} so‘m\n\n"
                "Taqdimotni tayyorlashni boshlash uchun quyidagi tugmani bosing."
            ),
            reply_markup=keyboard,
        )
    try:
        future = asyncio.run_coroutine_threadsafe(notify_user(), worker.loop)
        future.result(timeout=15)
    except Exception:
        current_app.logger.exception("Website order Telegram notification failed: %s", order["id"])
        refund_website_order(order["id"], "Telegram botga buyurtma xabari yuborilmadi")
        return jsonify(ok=False, error="Buyurtma xabari yuborilmadi. Mablag‘ balansga qaytarildi."), 503

    return jsonify(ok=True, order=order, message="Buyurtma botga yuborildi.")


@billing_bp.get("/api/wallet/orders/<order_id>")
@login_required
def wallet_order_status_api(order_id: str):
    with _db_session() as conn:
        row = conn.execute(
            "SELECT id, amount_uzs, status, created_at, paid_at "
            "FROM click_payment_orders WHERE id=? AND telegram_id=?",
            (order_id, _current_user_id()),
        ).fetchone()
    if not row:
        return jsonify(ok=False, error="To'lov buyurtmasi topilmadi."), 404
    return jsonify(ok=True, order=dict(row))


@billing_bp.post("/api/payments/click/prepare")
def click_prepare_api():
    return jsonify(click_prepare(request.form.to_dict()))


@billing_bp.post("/api/payments/click/complete")
def click_complete_api():
    return jsonify(click_complete(request.form.to_dict()))


@billing_bp.get("/billing/return")
def click_return():
    # Returning from Click is not proof of payment. The page polls server-side status.
    order_id = request.args.get("order", "")
    if not session.get("telegram_id"):
        return redirect(url_for("billing.billing_home"))
    return render_template(
        "billing.html",
        authenticated=True,
        user_name=session.get("display_name", ""),
        csrf_token=_csrf_token(),
        login_ready=telegram_login_ready(),
        bot_username=settings.telegram_bot_username,
        is_admin=bool(settings.admin_id and int(session.get("telegram_id", 0)) == settings.admin_id),
        min_topup=MIN_TOPUP_UZS,
        max_topup=MAX_TOPUP_UZS,
        return_order_id=order_id,
    )


@billing_bp.get("/api/billing/admin/users")
@website_admin_required
def billing_admin_users():
    query = request.args.get("q", "").strip()[:80]
    if len(query) < 2:
        return jsonify(ok=True, items=[])
    with _db_session() as conn:
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        name_expr = "full_name" if "full_name" in columns else (
            "TRIM(COALESCE(first_name,'') || ' ' || COALESCE(last_name,''))"
            if {"first_name", "last_name"}.issubset(columns) else "''"
        )
        rows = conn.execute(
            f"SELECT u.telegram_id, u.username, {name_expr} AS full_name, "
            "COALESCE(w.balance_uzs,0) AS balance_uzs "
            "FROM users u LEFT JOIN wallets w ON w.telegram_id=u.telegram_id "
            "WHERE CAST(u.telegram_id AS TEXT)=? OR u.username LIKE ? "
            f"OR {name_expr} LIKE ? ORDER BY u.telegram_id DESC LIMIT 30",
            (query, f"%{query.lstrip('@')}%", f"%{query}%"),
        ).fetchall()
    return jsonify(ok=True, items=[dict(row) for row in rows])


@billing_bp.get("/api/billing/admin/audit")
@website_admin_required
def billing_admin_audit():
    with _db_session() as conn:
        rows = conn.execute(
            "SELECT admin_telegram_id, user_telegram_id, amount_uzs, reason, created_at "
            "FROM wallet_admin_audit ORDER BY id DESC LIMIT 50"
        ).fetchall()
    return jsonify(ok=True, items=[dict(row) for row in rows])


@billing_bp.get("/api/billing/admin/orders")
@website_admin_required
def billing_admin_orders():
    with _db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, telegram_id, topic, slide_count, template_name, price_uzs,
                   status, presentation_request_id, created_at, updated_at
            FROM website_presentation_orders
            ORDER BY created_at DESC LIMIT 100
            """
        ).fetchall()
    return jsonify(ok=True, items=[dict(row) for row in rows])


@billing_bp.get("/api/billing/admin/payments")
@website_admin_required
def billing_admin_payments():
    with _db_session() as conn:
        rows = conn.execute(
            """
            SELECT p.id, p.telegram_id, p.amount_uzs, p.status, p.created_at, p.paid_at,
                   t.click_trans_id
            FROM click_payment_orders p
            LEFT JOIN click_transactions t ON t.payment_order_id=p.id
            ORDER BY p.created_at DESC LIMIT 100
            """
        ).fetchall()
    return jsonify(ok=True, items=[dict(row) for row in rows])


@billing_bp.post("/api/billing/admin/wallet-adjust")
@website_admin_required
def billing_admin_wallet_adjust():
    if not _csrf_valid():
        return jsonify(ok=False, error="CSRF tekshiruvi bajarilmadi."), 403
    payload = request.get_json(silent=True) or {}
    try:
        user_id = int(payload.get("telegram_id", 0))
        amount = int(payload.get("amount_uzs", 0))
        reason = str(payload.get("reason", "")).strip()[:300]
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Ma'lumotlar noto'g'ri."), 400
    if user_id <= 0 or amount == 0 or not reason:
        return jsonify(ok=False, error="Foydalanuvchi, summa va sabab kiritilishi shart."), 400

    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "INSERT OR IGNORE INTO wallets(telegram_id, balance_uzs) VALUES(?,0)",
            (user_id,),
        )
        wallet = conn.execute(
            "SELECT balance_uzs FROM wallets WHERE telegram_id=?",
            (user_id,),
        ).fetchone()
        new_balance = int(wallet["balance_uzs"]) + amount
        if new_balance < 0:
            conn.rollback()
            return jsonify(ok=False, error="Balans manfiy bo'lishi mumkin emas."), 409
        conn.execute(
            "UPDATE wallets SET balance_uzs=?, updated_at=CURRENT_TIMESTAMP WHERE telegram_id=?",
            (new_balance, user_id),
        )
        conn.execute(
            """
            INSERT INTO wallet_transactions(
                telegram_id, amount_uzs, balance_after_uzs, transaction_type,
                external_ref, description
            ) VALUES(?,?,?,?,?,?)
            """,
            (
                user_id, amount, new_balance, "admin_adjustment",
                f"admin:{uuid.uuid4().hex}", reason,
            ),
        )
        conn.execute(
            """
            INSERT INTO wallet_admin_audit(admin_telegram_id, user_telegram_id, amount_uzs, reason)
            VALUES(?,?,?,?)
            """,
            (_current_user_id(), user_id, amount, reason),
        )
        conn.commit()
        return jsonify(ok=True, balance_uzs=new_balance)
    except Exception:
        conn.rollback()
        current_app.logger.exception("Admin wallet adjustment failed")
        return jsonify(ok=False, error="Balansni o'zgartirishda xato."), 500
    finally:
        conn.close()


def initialize_billing() -> None:
    init_billing_schema()
    with _db_session() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS wallet_admin_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                admin_telegram_id INTEGER NOT NULL,
                user_telegram_id INTEGER NOT NULL,
                amount_uzs INTEGER NOT NULL,
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
