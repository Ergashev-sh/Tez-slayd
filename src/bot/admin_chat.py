"""Full Telegram-chat administration for Tez Slayd.

The module is mounted as a child of miniapp_only_router; main_bot keeps exactly
one top-level router. Every callback and message entrypoint checks admin access.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
import sqlite3
import time
import zipfile
from datetime import datetime, timezone
from html import escape
from pathlib import Path, PurePosixPath

from aiogram import F, Router
from aiogram.exceptions import TelegramRetryAfter
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message,
)

import main_bot
from src.billing import wallet
from src.jobs import queue as generation_queue
from src.templates import catalog

log = logging.getLogger("tez-slayd.admin-chat")
router = Router(name="admin_chat")
ROOT = Path(__file__).resolve().parents[2]
UPLOAD_ROOT = ROOT / "New dizayn" / "src" / "static" / "uploaded_templates"


class AdminChatStates(StatesGroup):
    waiting_reject_reason = State()
    waiting_template_file = State()
    waiting_warehouse_group = State()
    waiting_storage_topic = State()
    waiting_broadcast_message = State()
    waiting_setting_value = State()
    waiting_admin_id = State()


def _db():
    return main_bot._db_connection()


def _ensure(conn: sqlite3.Connection) -> None:
    wallet.ensure_wallet_schema(conn)
    catalog.ensure_template_catalog_schema(conn)
    conn.execute("""CREATE TABLE IF NOT EXISTS miniapp_orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT, telegram_id INTEGER NOT NULL,
        topic TEXT NOT NULL, slide_count INTEGER NOT NULL,
        template_id TEXT NOT NULL, template_name TEXT NOT NULL,
        amount_uzs INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
        error_message TEXT, file_name TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, finished_at TEXT
    )""")
    from src.bot import presentation_storage
    presentation_storage.ensure_schema(conn)
    generation_queue.ensure_generation_jobs(conn)


def _is_admin(telegram_id: int) -> bool:
    if main_bot.settings.admin_id == telegram_id:
        return True
    try:
        with _db() as conn:
            _ensure(conn)
            return conn.execute(
                "SELECT 1 FROM admins WHERE telegram_id=?", (telegram_id,)
            ).fetchone() is not None
    except sqlite3.Error:
        log.exception("Admin access lookup failed")
        return False


async def is_admin(telegram_id: int | None) -> bool:
    return bool(telegram_id and await asyncio.to_thread(_is_admin, int(telegram_id)))


async def require_admin(event: Message | CallbackQuery) -> bool:
    user = event.from_user
    if user and await is_admin(user.id):
        return True
    if isinstance(event, CallbackQuery):
        await event.answer("Bu amal faqat administrator uchun.", show_alert=True)
    else:
        await event.answer("Bu bo‘lim faqat administrator uchun.")
    return False


def _menu() -> InlineKeyboardMarkup:
    rows = [
        [("📊 Statistika", "adm:stats"), ("🧾 Cheklar (Kutilayotgan)", "adm:payments")],
        [("📝 Buyurtmalar", "adm:orders"), ("🎨 Shablonlar", "adm:templates")],
        [("🗄 Omborxona (Guruh ulash)", "adm:warehouse")],
        [("📨 Ommaviy xabar", "adm:broadcast"), ("💰 Narxlar va Rekvizitlar", "adm:pricing")],
        [("👤 Adminlar", "adm:admins"), ("🔄 Yangilash", "adm:refresh")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=label, callback_data=data) for label, data in row]
        for row in rows
    ])


async def show_admin_menu(message: Message) -> None:
    await message.answer("🛠 <b>Admin boshqaruv paneli</b>\nKerakli bo‘limni tanlang:", reply_markup=_menu())


def _settings_get(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute(
        "SELECT setting_value FROM app_settings WHERE setting_key=?", (key,)
    ).fetchone()
    return str(row["setting_value"]) if row else default


def _settings_set(conn: sqlite3.Connection, key: str, value: str, actor: int) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute("""INSERT INTO app_settings(setting_key,setting_value,updated_by,updated_at)
        VALUES(?,?,?,?) ON CONFLICT(setting_key) DO UPDATE SET
        setting_value=excluded.setting_value,updated_by=excluded.updated_by,
        updated_at=excluded.updated_at""", (key, value, actor, now))


def _fmt(value: int) -> str:
    return f"{int(value):,}".replace(",", " ")


def _button(label: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=label, callback_data=data)


async def _show_stats(message: Message) -> None:
    today = datetime.now(timezone.utc).date().isoformat()
    with _db() as conn:
        _ensure(conn)
        users = conn.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
        new_users = conn.execute("SELECT COUNT(*) n FROM users WHERE substr(created_at,1,10)=?", (today,)).fetchone()["n"]
        total_orders = conn.execute("SELECT COUNT(*) n FROM miniapp_orders").fetchone()["n"]
        today_orders = conn.execute("SELECT COUNT(*) n FROM miniapp_orders WHERE substr(created_at,1,10)=?", (today,)).fetchone()["n"]
        total_income = conn.execute("""SELECT COALESCE(SUM(amount_uzs),0) n FROM wallet_ledger
            WHERE direction='credit' AND reason='manual_topup'""").fetchone()["n"]
        today_income = conn.execute("""SELECT COALESCE(SUM(amount_uzs),0) n FROM wallet_ledger
            WHERE direction='credit' AND reason='manual_topup' AND substr(created_at,1,10)=?""", (today,)).fetchone()["n"]
        pending = conn.execute("SELECT COUNT(*) n FROM manual_payments WHERE status='pending_review'").fetchone()["n"]
    await message.answer(
        "📊 <b>Statistika</b>\n"
        f"👥 Jami foydalanuvchilar: <b>{users}</b>\n"
        f"🆕 Bugungi yangi: <b>{new_users}</b>\n"
        f"📑 Jami taqdimotlar: <b>{total_orders}</b>\n"
        f"📅 Bugungi taqdimotlar: <b>{today_orders}</b>\n"
        f"💰 Jami tushum: <b>{_fmt(total_income)} so‘m</b>\n"
        f"💵 Bugungi tushum: <b>{_fmt(today_income)} so‘m</b>\n"
        f"🧾 Tekshiruvdagi cheklar: <b>{pending}</b>",
        reply_markup=_menu(),
    )


def _payment_keyboard(payment_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        _button("✅ Tasdiqlash", f"adm_pay:ok:{payment_id}"),
        _button("❌ Rad etish", f"adm_pay:no:{payment_id}"),
    ]])


async def send_pending_receipts(bot, chat_id: int | None = None) -> int:
    with _db() as conn:
        _ensure(conn)
        rows = conn.execute("""SELECT p.payment_id,p.telegram_id,p.amount_uzs,
            p.receipt_file_id,u.username,u.first_name,u.last_name
            FROM manual_payments p LEFT JOIN users u ON u.telegram_id=p.telegram_id
            WHERE p.status='pending_review' ORDER BY p.id""").fetchall()
    sent = 0
    for row in rows:
        username = f"@{row['username']}" if row["username"] else "username yo‘q"
        name = " ".join(x for x in (row["first_name"], row["last_name"]) if x) or "—"
        caption = (
            "🧾 <b>Yangi to‘lov cheki</b>\n"
            f"👤 {escape(name)} ({escape(username)})\n"
            f"🆔 User ID: <code>{row['telegram_id']}</code>\n"
            f"🔖 Payment ID: <code>{escape(row['payment_id'])}</code>\n"
            f"💰 Summa: <b>{_fmt(row['amount_uzs'])} so‘m</b>"
        )
        target = chat_id if chat_id is not None else int(row["telegram_id"])
        try:
            await bot.send_photo(
                target, row["receipt_file_id"], caption=caption,
                reply_markup=_payment_keyboard(row["payment_id"]),
            )
            sent += 1
        except Exception:
            log.exception("Could not send pending receipt %s to %s", row["payment_id"], target)
    return sent


async def notify_receipt(bot, payment_id: str, user_id: int, file_id: str) -> None:
    with _db() as conn:
        _ensure(conn)
        row = conn.execute("""SELECT p.amount_uzs,u.username,u.first_name,u.last_name
            FROM manual_payments p LEFT JOIN users u ON u.telegram_id=p.telegram_id
            WHERE p.payment_id=? AND p.telegram_id=? AND p.status='pending_review'""",
            (payment_id, user_id)).fetchone()
        admins = {int(r["telegram_id"]) for r in conn.execute("SELECT telegram_id FROM admins")}
        if main_bot.settings.admin_id:
            admins.add(int(main_bot.settings.admin_id))
        warehouse = _settings_get(conn, "warehouse_chat_id")
    if not row:
        return
    caption = (
        "🧾 <b>Yangi to‘lov cheki</b>\n"
        f"👤 @{escape(row['username'] or 'username_yo‘q')}\n"
        f"🆔 User ID: <code>{user_id}</code>\n"
        f"🔖 Payment ID: <code>{escape(payment_id)}</code>\n"
        f"💰 Summa: <b>{_fmt(row['amount_uzs'])} so‘m</b>"
    )
    targets = admins | ({int(warehouse)} if warehouse else set())
    for target in targets:
        try:
            await bot.send_photo(target, file_id, caption=caption,
                                 reply_markup=_payment_keyboard(payment_id))
        except Exception:
            log.exception("Receipt notification failed for target %s", target)


@router.callback_query(F.data.startswith("adm:"))
async def admin_sections(callback: CallbackQuery, state: FSMContext) -> None:
    if not await require_admin(callback):
        return
    action = callback.data.split(":", 1)[1]
    await callback.answer()
    msg = callback.message
    if action in {"refresh", "home"}:
        await show_admin_menu(msg)
    elif action == "stats":
        await _show_stats(msg)
    elif action == "payments":
        count = await send_pending_receipts(callback.bot, msg.chat.id)
        await msg.answer(f"🧾 Kutilayotgan chek: {count} ta yuborildi.", reply_markup=_menu())
    elif action == "orders":
        await show_orders(msg)
    elif action == "templates":
        await show_templates(msg)
    elif action == "warehouse":
        await show_warehouse(msg)
    elif action == "broadcast":
        await state.set_state(AdminChatStates.waiting_broadcast_message)
        await msg.answer("📨 Barchaga yuboriladigan matn, rasm, video yoki hujjatni yuboring. Bekor qilish: /cancel")
    elif action == "pricing":
        await show_pricing(msg)
    elif action == "admins":
        await show_admins(msg)


async def show_orders(message: Message) -> None:
    with _db() as conn:
        _ensure(conn)
        rows = conn.execute("SELECT id,telegram_id,topic,slide_count,template_name,amount_uzs,status,created_at,updated_at,error_message FROM miniapp_orders ORDER BY id DESC LIMIT 10").fetchall()
    if not rows:
        await message.answer("Buyurtmalar hozircha yo‘q.", reply_markup=_menu())
        return
    for row in rows:
        text = (f"📝 <b>Buyurtma #{row['id']}</b>\n"
                f"👤 User: <code>{row['telegram_id']}</code>\n"
                f"📌 {escape(row['topic'][:180])}\n"
                f"📊 {row['slide_count']} slayd | 🎨 {escape(row['template_name'])}\n"
                f"💰 {_fmt(row['amount_uzs'])} so‘m | Holat: <b>{escape(row['status'])}</b>\n"
                f"🕒 {escape(row['created_at'])}")
        retryable = row["status"] == "failed"
        if row["status"] in {"processing", "queued"}:
            try:
                updated = datetime.fromisoformat(str(row["updated_at"]).replace("Z", "+00:00"))
                if updated.tzinfo is None:
                    updated = updated.replace(tzinfo=timezone.utc)
                retryable = (datetime.now(timezone.utc) - updated).total_seconds() >= 900
            except (TypeError, ValueError):
                retryable = False
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            _button("🔄 Qayta navbatga qo‘yish", f"adm_order:retry:{row['id']}")
        ]]) if retryable else None
        await message.answer(text, reply_markup=kb)
    await message.answer("Admin menyu:", reply_markup=_menu())


async def show_templates(message: Message) -> None:
    with _db() as conn:
        _ensure(conn)
        rows = catalog.list_packages(conn)
    if not rows:
        await message.answer("Shablonlar topilmadi.", reply_markup=_menu())
    for row in rows:
        text = (f"🎨 <b>{escape(row['display_name'])}</b>\n"
                f"ID: <code>{escape(row['template_id'])}</code> | v{escape(row['version'])}\n"
                f"Holat: <b>{escape(row['status'])}</b>")
        buttons = []
        if row["status"] != "active":
            buttons.append(_button("✅ Faollashtirish", f"adm_tpl:publish:{row['template_id']}:{row['version']}"))
        if row["status"] != "archived":
            buttons.append(_button("⏸ Arxivlash", f"adm_tpl:archive:{row['template_id']}:{row['version']}"))
        if buttons:
            await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[buttons]))
        else:
            await message.answer(text)
    await message.answer("Yangi paket uchun ZIP yoki JSON manifest yuboring:", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
        _button("➕ Yangi shablon yuklash", "adm_tpl:upload")
    ], [_button("⬅️ Admin menyu", "adm:home")]]))


@router.message(Command("ombor_mavzu"), F.chat.type.in_({"group", "supergroup"}))
async def warehouse_topic_command(message: Message) -> None:
    """Serve the warehouse topic command in the exact forum topic it came from."""
    if not await is_admin(message.from_user.id if message.from_user else None):
        await message.bot.send_message(
            chat_id=message.chat.id,
            message_thread_id=message.message_thread_id,
            text="Bu buyruq faqat administrator uchun.",
        )
        return
    parts = (message.text or "").split(maxsplit=1)
    action = parts[1].strip().split(maxsplit=1)[0].casefold() if len(parts) > 1 else ""
    if action != "templates":
        response = "Foydalanish: /ombor_mavzu templates"
    else:
        with _db() as conn:
            _ensure(conn)
            rows = catalog.list_packages(conn)
        if rows:
            response = "🎨 <b>Shablonlar</b>\\n" + "\\n".join(
                f"• <b>{escape(row['display_name'])}</b> — <code>{escape(row['template_id'])}</code> ({escape(row['status'])})"
                for row in rows[:40]
            )
        else:
            response = "Shablonlar topilmadi."
    await message.bot.send_message(
        chat_id=message.chat.id,
        message_thread_id=message.message_thread_id,
        text=response,
        parse_mode="HTML",
    )


async def show_warehouse(message: Message) -> None:
    with _db() as conn:
        _ensure(conn)
        chat_id = _settings_get(conn, "storage_channel_id") or _settings_get(conn, "warehouse_chat_id")
        thread_id = _settings_get(conn, "storage_presentations_thread_id")
    info = "Ulanmagan"
    if chat_id:
        try:
            chat = await message.bot.get_chat(int(chat_id))
            info = f"{escape(chat.title or chat.full_name or str(chat.id))} (<code>{chat.id}</code>)"
        except Exception:
            info = f"<code>{escape(chat_id)}</code> (chat ma’lumoti olinmadi)"
    topic_info = f"\nMavzu «Taqdimotlar»: <code>{escape(thread_id)}</code>" if thread_id else "\nMavzu «Taqdimotlar»: <b>ulanmagan</b>"
    await message.answer("🗄 <b>Omborxona</b>\nJoriy guruh: " + info + topic_info,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [_button("🔗 Guruh ulash", "adm_wh:connect"), _button("🧵 Taqdimotlar mavzusi ID", "adm_wh:topic")],
            [_button("❌ Guruhni uzish", "adm_wh:disconnect")],
            [_button("⬅️ Admin menyu", "adm:home")],
        ]))


async def show_pricing(message: Message) -> None:
    with _db() as conn:
        _ensure(conn)
        values = {key: _settings_get(conn, key) for key in
                  ("base_price_uzs", "extra_slide_uzs", "card_number", "card_holder")}
    await message.answer(
        "💰 <b>Narxlar va rekvizitlar</b>\n"
        f"Boshlang‘ich narx: <b>{escape(values['base_price_uzs'] or '0')}</b>\n"
        f"Qo‘shimcha slayd: <b>{escape(values['extra_slide_uzs'] or '0')}</b>\n"
        f"Karta: <code>{escape(values['card_number'] or '—')}</code>\n"
        f"Karta egasi: <b>{escape(values['card_holder'] or '—')}</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [_button("Boshlang‘ich narx", "adm_set:base_price_uzs"),
             _button("Qo‘shimcha slayd", "adm_set:extra_slide_uzs")],
            [_button("Karta raqami", "adm_set:card_number"),
             _button("Karta egasi", "adm_set:card_holder")],
            [_button("⬅️ Admin menyu", "adm:home")],
        ]))


async def show_admins(message: Message) -> None:
    with _db() as conn:
        _ensure(conn)
        rows = conn.execute("SELECT telegram_id FROM admins ORDER BY telegram_id").fetchall()
    primary = main_bot.settings.admin_id
    lines = [f"👤 Asosiy admin: <code>{primary}</code>"]
    for row in rows:
        lines.append(f"• <code>{row['telegram_id']}</code>")
    await message.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [_button("➕ Admin qo‘shish", "adm_admin:add")],
        [_button("➖ Admin o‘chirish", "adm_admin:remove")],
        [_button("⬅️ Admin menyu", "adm:home")],
    ]))


@router.callback_query(F.data.startswith("adm_pay:"))
async def payment_action(callback: CallbackQuery, state: FSMContext) -> None:
    if not await require_admin(callback):
        return
    _, action, payment_id = callback.data.split(":", 2)
    if action == "no":
        await state.set_state(AdminChatStates.waiting_reject_reason)
        await state.update_data(reject_payment_id=payment_id,
                                receipt_chat_id=callback.message.chat.id,
                                receipt_message_id=callback.message.message_id)
        await callback.answer()
        await callback.message.answer(f"❌ <code>{escape(payment_id)}</code> chekini rad etish sababini yozing:")
        return
    with _db() as conn:
        _ensure(conn)
        result = wallet.review_topup(conn, payment_id, admin_id=callback.from_user.id, approve=True)
    if result["result"] == "already_reviewed":
        await callback.answer("Bu chek avval ko‘rib chiqilgan.", show_alert=True)
        return
    if result["result"] != "approved":
        await callback.answer("Chek topilmadi.", show_alert=True)
        return
    await callback.message.edit_caption(
        caption=f"✅ Tasdiqlandi (Admin ID: <code>{callback.from_user.id}</code>)",
        reply_markup=None,
    )
    try:
        await callback.bot.send_message(
            result["telegram_id"],
            f"✅ To‘lovingiz tasdiqlandi! Balansingizga +{_fmt(result['amount_uzs'])} so‘m qo‘shildi."
        )
    except Exception:
        log.exception("Approved payment user notification failed: payment_id=%s", payment_id)
    await callback.answer("To‘lov tasdiqlandi.")


@router.message(AdminChatStates.waiting_reject_reason)
async def reject_reason(message: Message, state: FSMContext) -> None:
    if not await require_admin(message):
        return
    reason = (message.text or "").strip()
    if reason == "/cancel":
        await state.clear()
        await message.answer("Rad etish bekor qilindi.", reply_markup=_menu())
        return
    if not reason or len(reason) > 500:
        await message.answer("Rad etish sababi 1–500 belgi bo‘lishi kerak.")
        return
    data = await state.get_data()
    payment_id = str(data.get("reject_payment_id") or "")
    with _db() as conn:
        _ensure(conn)
        result = wallet.review_topup(conn, payment_id, admin_id=message.from_user.id,
                                     approve=False, rejection_reason=reason)
    await state.clear()
    if result["result"] != "rejected":
        await message.answer("Chek ko‘rib chiqilgan yoki topilmadi.", reply_markup=_menu())
        return
    try:
        await message.bot.send_message(
            result["telegram_id"],
            f"❌ To‘lov chekingiz rad etildi.\nSabab: {escape(reason)}"
        )
    except Exception:
        log.exception("Rejected payment user notification failed")
    await message.answer(f"❌ Chek rad etildi: {escape(payment_id)}", reply_markup=_menu())
    chat_id, msg_id = data.get("receipt_chat_id"), data.get("receipt_message_id")
    if chat_id and msg_id:
        try:
            await message.bot.edit_message_caption(
                int(chat_id), int(msg_id),
                caption=f"❌ Rad etildi (Admin ID: <code>{message.from_user.id}</code>)\nSabab: {escape(reason)}",
                reply_markup=None,
            )
        except Exception:
            log.exception("Receipt message update failed")


@router.callback_query(F.data.startswith("adm_tpl:"))
async def template_action(callback: CallbackQuery, state: FSMContext) -> None:
    if not await require_admin(callback):
        return
    parts = callback.data.split(":")
    action = parts[1]
    await callback.answer()
    if action == "upload":
        await state.set_state(AdminChatStates.waiting_template_file)
        await callback.message.answer("ZIP paket yoki JSON manifestni hujjat sifatida yuboring. ZIP ichida manifest.json bo‘lishi kerak.")
        return
    template_id, version = parts[2], parts[3]
    with _db() as conn:
        _ensure(conn)
        if action == "publish":
            result = catalog.publish_package(conn, template_id, version, callback.from_user.id)
        else:
            current = conn.execute(
                "SELECT status FROM template_packages WHERE template_id=? AND version=?",
                (template_id, version),
            ).fetchone()
            if current and current["status"] == "active":
                result = catalog.unpublish_package(conn, template_id, version, callback.from_user.id)
            elif current:
                conn.execute(
                    "UPDATE template_packages SET status='archived',updated_at=CURRENT_TIMESTAMP WHERE template_id=? AND version=?",
                    (template_id, version),
                )
                conn.execute(
                    """INSERT INTO audit_logs(actor_telegram_id,action,target_type,target_id,details,created_at)
                       VALUES(?,'archive','template',?,'',?)""",
                    (callback.from_user.id, f"{template_id}@{version}",
                     datetime.now(timezone.utc).isoformat(timespec="seconds")),
                )
                result = {"ok": True}
            else:
                result = {"ok": False, "error": "not_found"}
    await callback.message.answer("✅ Amal bajarildi." if result.get("ok") else "⚠️ Amal bajarilmadi.", reply_markup=_menu())
    await show_templates(callback.message)


def _safe_extract_zip(archive: Path, destination: Path) -> None:
    with zipfile.ZipFile(archive) as zf:
        total_size = 0
        members = zf.infolist()
        if len(members) > 1000:
            raise ValueError("ZIP ichida fayllar soni 1000 tadan oshmasligi kerak.")
        for member in members:
            total_size += int(member.file_size or 0)
            if total_size > 50 * 1024 * 1024:
                raise ValueError("ZIP ochilgandagi umumiy hajm 50 MB dan oshmasligi kerak.")
            raw = member.filename.replace("\\", "/")
            path = PurePosixPath(raw)
            if path.is_absolute() or any(part in {"..", ""} for part in path.parts):
                raise ValueError(f"ZIP ichida xavfli yo‘l: {raw}")
            if re.match(r"^[A-Za-z]:", raw):
                raise ValueError(f"ZIP ichida mutlaq yo‘l taqiqlangan: {raw}")
            target = destination.joinpath(*path.parts)
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)


async def _register_template_document(message: Message, state: FSMContext) -> None:
    doc = message.document
    if not doc:
        await message.answer("Iltimos, ZIP yoki JSON faylni document sifatida yuboring.")
        return
    name = (doc.file_name or "").lower()
    if not (name.endswith(".zip") or name.endswith(".json")):
        await message.answer("Faqat .zip yoki .json fayl qabul qilinadi.")
        return
    if doc.file_size and doc.file_size > 20 * 1024 * 1024:
        await message.answer("Fayl hajmi 20 MB dan oshmasligi kerak.")
        return
    base = UPLOAD_ROOT / f"upload-{message.from_user.id}-{message.message_id}"
    target = None
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True, exist_ok=True)
    temp = base / (doc.file_name or "package")
    await message.bot.download(doc, destination=temp)
    try:
        if name.endswith(".zip"):
            extract = base / "extracted"
            extract.mkdir()
            _safe_extract_zip(temp, extract)
            manifests = list(extract.rglob("manifest.json"))
            if len(manifests) != 1:
                raise ValueError("ZIP ichida aynan bitta manifest.json bo‘lishi kerak.")
            manifest_path = manifests[0]
            package_root = manifest_path.parent
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        else:
            manifest = json.loads(temp.read_text(encoding="utf-8"))
            package_root = base
        if not isinstance(manifest, dict):
            raise ValueError("manifest.json JSON obyekt bo‘lishi kerak.")
        template_id, version = str(manifest.get("template_id") or ""), str(manifest.get("version") or "")
        target = UPLOAD_ROOT / template_id / version
        if not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", template_id) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
            raise ValueError("template_id yoki version noto‘g‘ri.")
        if target.exists():
            raise ValueError("Bu template_id/version papkasi allaqachon mavjud.")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(package_root, target)
        manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8")) if (target / "manifest.json").exists() else manifest
        assets = manifest.get("assets", {})
        if isinstance(assets, dict):
            for key, value in list(assets.items()):
                rel = PurePosixPath(str(value).replace("\\", "/"))
                if rel.is_absolute() or ".." in rel.parts:
                    raise ValueError(f"assets.{key} xavfli yo‘l.")
                asset_path = target.joinpath(*rel.parts)
                manifest["assets"][key] = str(asset_path.relative_to(ROOT)).replace("\\", "/")
        (target / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        errors = catalog.validate_manifest(manifest, ROOT)
        if errors:
            shutil.rmtree(target, ignore_errors=True)
            await message.answer("❌ Manifest xatolari:\n" + "\n".join(f"• {escape(e)}" for e in errors[:20]))
            return
        with _db() as conn:
            _ensure(conn)
            result = catalog.register_package(conn, manifest, ROOT, uploaded_by=message.from_user.id)
        if not result.get("ok"):
            shutil.rmtree(target, ignore_errors=True)
            await message.answer("❌ Ro‘yxatdan o‘tmadi:\n" + "\n".join(f"• {escape(e)}" for e in result.get("errors", [])))
            return
        await state.clear()
        await message.answer(
            f"✅ Shablon draft sifatida saqlandi: <b>{escape(template_id)}@{escape(version)}</b>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                _button("🚀 Darhol nashr qilish", f"adm_tpl:publish:{template_id}:{version}")
            ]]))
    except (ValueError, OSError, zipfile.BadZipFile, json.JSONDecodeError) as exc:
        if target is not None:
            shutil.rmtree(target, ignore_errors=True)
        await message.answer(f"❌ Yuklash xatosi: {escape(str(exc)[:700])}")
    finally:
        shutil.rmtree(base, ignore_errors=True)


@router.message(AdminChatStates.waiting_template_file, F.document)
async def template_file_received(message: Message, state: FSMContext) -> None:
    if await require_admin(message):
        await _register_template_document(message, state)


@router.callback_query(F.data.startswith("adm_wh:"))
async def warehouse_action(callback: CallbackQuery, state: FSMContext) -> None:
    if not await require_admin(callback):
        return
    action = callback.data.split(":")[1]
    if action == "connect":
        await state.set_state(AdminChatStates.waiting_warehouse_group)
        await callback.message.answer("Forum guruh ID sini (-100...) yuboring yoki guruhdan xabarni forward qiling. Bot administrator bo‘lishi shart.")
    elif action == "topic":
        await state.set_state(AdminChatStates.waiting_storage_topic)
        await callback.message.answer("«Taqdimotlar» forum mavzusining message_thread_id raqamini yuboring.")
    else:
        with _db() as conn:
            _ensure(conn)
            _settings_set(conn, "warehouse_chat_id", "", callback.from_user.id)
            _settings_set(conn, "storage_channel_id", "", callback.from_user.id)
            _settings_set(conn, "storage_presentations_thread_id", "", callback.from_user.id)
        await callback.message.answer("Ombor guruhi uzildi.", reply_markup=_menu())
    await callback.answer()


@router.message(AdminChatStates.waiting_warehouse_group)
async def warehouse_group_received(message: Message, state: FSMContext) -> None:
    if not await require_admin(message):
        return
    if (message.text or "").strip() == "/cancel":
        await state.clear()
        await message.answer("Guruh ulash bekor qilindi.", reply_markup=_menu())
        return
    forward_chat = getattr(message, "forward_from_chat", None)
    if forward_chat is None:
        origin = getattr(message, "forward_origin", None)
        forward_chat = getattr(origin, "chat", None) if origin else None
    raw = str(forward_chat.id) if forward_chat else (message.text or "").strip()
    try:
        chat_id = int(raw)
        chat = await message.bot.get_chat(chat_id)
        member = await message.bot.get_chat_member(chat_id, message.bot.id)
        if member.status not in {"administrator", "creator"}:
            raise ValueError("Bot guruhda administrator bo‘lishi kerak.")
        await message.bot.send_message(chat_id, "✅ Tez Slayd omborxona guruhi sinov xabari.")
        await message.bot.send_document(
            chat_id, BufferedInputFile(b"Tez Slayd warehouse connectivity test.", filename="tez-slayd-test.txt")
        )
        with _db() as conn:
            _ensure(conn)
            _settings_set(conn, "warehouse_chat_id", str(chat_id), message.from_user.id)
            _settings_set(conn, "storage_channel_id", str(chat_id), message.from_user.id)
        await state.clear()
        await message.answer(f"✅ Ombor ulandi: <b>{escape(chat.title or str(chat_id))}</b> (<code>{chat_id}</code>)", reply_markup=_menu())
    except (ValueError, TypeError) as exc:
        await message.answer(f"❌ {escape(str(exc))}")
    except Exception:
        log.exception("Warehouse connection validation failed")
        await message.answer("❌ Guruhga kirish yoki xabar yuborish imkoni bo‘lmadi. Botni guruhga admin qiling.")


@router.message(AdminChatStates.waiting_storage_topic)
async def storage_topic_received(message: Message, state: FSMContext) -> None:
    if not await require_admin(message):
        return
    raw = (message.text or "").strip()
    if raw == "/cancel":
        await state.clear()
        await message.answer("Mavzu sozlamasi bekor qilindi.", reply_markup=_menu())
        return
    try:
        thread_id = int(raw)
        if thread_id <= 0:
            raise ValueError("Thread ID musbat butun son bo‘lishi kerak.")
        with _db() as conn:
            _ensure(conn)
            chat_raw = _settings_get(conn, "storage_channel_id") or _settings_get(conn, "warehouse_chat_id")
        if not chat_raw:
            raise ValueError("Avval ombor forum guruhini ulang.")
        await message.bot.send_message(
            int(chat_raw), "✅ Tez Slayd «Taqdimotlar» mavzusi ulandi.",
            message_thread_id=thread_id,
        )
        with _db() as conn:
            _ensure(conn)
            _settings_set(conn, "storage_presentations_thread_id", str(thread_id), message.from_user.id)
        await state.clear()
        await message.answer(f"✅ «Taqdimotlar» mavzusi ulandi: <code>{thread_id}</code>", reply_markup=_menu())
    except ValueError as exc:
        await message.answer(f"❌ {escape(str(exc))}")
    except Exception:
        log.exception("Storage presentations topic validation failed")
        await message.answer("❌ Mavzuga xabar yuborilmadi. Botni forum guruhda administrator qiling va thread ID ni tekshiring.")


@router.callback_query(F.data.startswith("adm_set:"))
async def setting_action(callback: CallbackQuery, state: FSMContext) -> None:
    if not await require_admin(callback):
        return
    key = callback.data.split(":", 1)[1]
    if key not in {"base_price_uzs", "extra_slide_uzs", "card_number", "card_holder"}:
        await callback.answer("Noma’lum sozlama.", show_alert=True)
        return
    await state.set_state(AdminChatStates.waiting_setting_value)
    await state.update_data(setting_key=key)
    await callback.message.answer(f"{key} uchun yangi qiymatni yuboring:")
    await callback.answer()


@router.message(AdminChatStates.waiting_setting_value)
async def setting_value_received(message: Message, state: FSMContext) -> None:
    if not await require_admin(message):
        return
    if (message.text or "").strip() == "/cancel":
        await state.clear()
        await message.answer("Sozlama tahriri bekor qilindi.", reply_markup=_menu())
        return
    data = await state.get_data()
    key = data.get("setting_key")
    value = (message.text or "").strip()
    if key in {"base_price_uzs", "extra_slide_uzs"}:
        try:
            number = int(value)
            if number < (1 if key == "base_price_uzs" else 0) or number > 10_000_000:
                raise ValueError
        except ValueError:
            await message.answer("Narx musbat butun son bo‘lishi kerak.")
            return
    if key == "card_number":
        digits = re.sub(r"\D", "", value)
        if re.fullmatch(r"[0-9\s-]+", value) is None or not 12 <= len(digits) <= 19:
            await message.answer("Karta raqami 12–19 ta raqam bo‘lishi kerak.")
            return
    if key == "card_holder" and not 2 <= len(value) <= 100:
        await message.answer("Karta egasi 2–100 belgi bo‘lishi kerak.")
        return
    with _db() as conn:
        _ensure(conn)
        _settings_set(conn, key, value, message.from_user.id)
    await state.clear()
    await message.answer("✅ Sozlama saqlandi.", reply_markup=_menu())


@router.callback_query(F.data.startswith("adm_admin:"))
async def admin_management_action(callback: CallbackQuery, state: FSMContext) -> None:
    if not await require_admin(callback):
        return
    if callback.from_user.id != main_bot.settings.admin_id:
        await callback.answer("Adminlar ro‘yxatini faqat asosiy admin boshqaradi.", show_alert=True)
        return
    action = callback.data.split(":")[1]
    if action == "add":
        await state.set_state(AdminChatStates.waiting_admin_id)
        await state.update_data(admin_action="add")
        await callback.message.answer("Yangi adminning Telegram ID sini yuboring:")
    else:
        await state.set_state(AdminChatStates.waiting_admin_id)
        await state.update_data(admin_action="remove")
        await callback.message.answer("O‘chiriladigan adminning Telegram ID sini yuboring (asosiy admin o‘chirilmaydi):")
    await callback.answer()


@router.message(AdminChatStates.waiting_admin_id)
async def admin_id_received(message: Message, state: FSMContext) -> None:
    if not await require_admin(message):
        return
    if message.from_user.id != main_bot.settings.admin_id:
        await state.clear()
        await message.answer("Adminlar ro‘yxatini faqat asosiy admin boshqaradi.", reply_markup=_menu())
        return
    if (message.text or "").strip() == "/cancel":
        await state.clear()
        await message.answer("Adminlar tahriri bekor qilindi.", reply_markup=_menu())
        return
    try:
        target = int((message.text or "").strip())
        if target <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Telegram ID musbat butun son bo‘lishi kerak.")
        return
    data = await state.get_data()
    action = data.get("admin_action")
    primary = main_bot.settings.admin_id
    if action == "remove" and target == primary:
        await message.answer("Asosiy adminni o‘chirib bo‘lmaydi.")
        return
    with _db() as conn:
        _ensure(conn)
        if action == "add":
            conn.execute("INSERT OR IGNORE INTO admins(telegram_id,role,added_by) VALUES(?,'admin',?)",
                         (target, message.from_user.id))
        else:
            conn.execute("DELETE FROM admins WHERE telegram_id=?", (target,))
    await state.clear()
    await message.answer("✅ Adminlar ro‘yxati yangilandi.", reply_markup=_menu())
    await show_admins(message)


@router.message(AdminChatStates.waiting_broadcast_message)
async def broadcast_message_received(message: Message, state: FSMContext) -> None:
    if not await require_admin(message):
        return
    if message.text and message.text.strip() == "/cancel":
        await state.clear()
        await message.answer("Ommaviy xabar bekor qilindi.", reply_markup=_menu())
        return
    if not (message.text or message.photo or message.video or message.document):
        await message.answer("Matn, rasm, video yoki hujjat yuboring.")
        return
    with _db() as conn:
        _ensure(conn)
        count = conn.execute("SELECT COUNT(*) n FROM users WHERE COALESCE(is_blocked,0)=0").fetchone()["n"]
    await state.update_data(broadcast_chat_id=message.chat.id, broadcast_message_id=message.message_id,
                            broadcast_count=int(count))
    await state.set_state(None)
    await message.bot.copy_message(message.chat.id, message.chat.id, message.message_id)
    await message.answer(
        f"Oldindan ko‘rish. {count} ta faol foydalanuvchiga yuborilsinmi?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            _button(f"✅ Barchaga yuborish ({count} ta user)", "adm_bc:send"),
            _button("❌ Bekor qilish", "adm_bc:cancel"),
        ]]))


@router.callback_query(F.data.startswith("adm_bc:"))
async def broadcast_confirm(callback: CallbackQuery, state: FSMContext) -> None:
    if not await require_admin(callback):
        return
    action = callback.data.split(":")[1]
    data = await state.get_data()
    await state.clear()
    await callback.answer()
    if action == "cancel":
        await callback.message.answer("Ommaviy xabar bekor qilindi.", reply_markup=_menu())
        return
    asyncio.create_task(_broadcast_worker(
        callback.bot, callback.from_user.id, int(data.get("broadcast_chat_id", callback.message.chat.id)),
        int(data.get("broadcast_message_id", 0)),
    ))
    await callback.message.answer("📨 Ommaviy xabar yuborish boshlandi. Yakunda hisobot beraman.")


async def _broadcast_worker(bot, admin_id: int, source_chat: int, source_message: int) -> None:
    with _db() as conn:
        _ensure(conn)
        users = [int(row["telegram_id"]) for row in conn.execute(
            "SELECT telegram_id FROM users WHERE COALESCE(is_blocked,0)=0").fetchall()]
    sent = failed = 0
    for user_id in users:
        try:
            await bot.copy_message(user_id, source_chat, source_message)
            sent += 1
        except TelegramRetryAfter as exc:
            await asyncio.sleep(float(exc.retry_after) + 0.2)
            try:
                await bot.copy_message(user_id, source_chat, source_message)
                sent += 1
            except Exception:
                failed += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)
    await bot.send_message(admin_id, f"📨 <b>Ommaviy xabar yakunlandi</b>\nYuborildi: {sent}\nXatolik/bloklagan: {failed}")


@router.callback_query(F.data.startswith("adm_order:"))
async def retry_order(callback: CallbackQuery) -> None:
    if not await require_admin(callback):
        return
    order_id = int(callback.data.split(":")[2])
    with _db() as conn:
        _ensure(conn)
        if not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM miniapp_orders WHERE id=?", (order_id,)).fetchone()
        if not row:
            await callback.answer("Buyurtma topilmadi.", show_alert=True)
            return
        if row["status"] not in {"failed", "processing", "queued"}:
            await callback.answer("Faqat failed yoki tiqilib qolgan buyurtma qayta navbatga qo‘yiladi.", show_alert=True)
            return
        if row["status"] in {"processing", "queued"}:
            try:
                updated = datetime.fromisoformat(str(row["updated_at"]).replace("Z", "+00:00"))
                if updated.tzinfo is None:
                    updated = updated.replace(tzinfo=timezone.utc)
                age = (datetime.now(timezone.utc) - updated).total_seconds()
            except (TypeError, ValueError):
                age = 0
            if age < 900:
                await callback.answer("Buyurtma hali faol. 15 daqiqadan keyin tiqilib qolgan bo‘lsa qayta urinib ko‘ring.", show_alert=True)
                return
        job = conn.execute("SELECT * FROM generation_jobs WHERE order_id=?", (order_id,)).fetchone()
        if row["status"] in {"processing", "queued"} and job and job["status"] == "processing":
            locked_at = job["locked_at"]
            if locked_at is not None and time.time() - float(locked_at) < 180:
                await callback.answer("Worker hali buyurtma ustida ishlayapti; qayta navbatga qo‘yilmadi.", show_alert=True)
                return
        if row["status"] == "failed" and job and job["refund_done"]:
            try:
                wallet.post_wallet_entry(conn, int(row["telegram_id"]), int(row["amount_uzs"]),
                    "debit", "presentation_order_retry", "order", str(order_id),
                    f"order-retry-debit:{order_id}:{datetime.now(timezone.utc).timestamp()}")
            except ValueError as exc:
                await callback.answer(str(exc), show_alert=True)
                return
        previous_status = str(row["status"])
        conn.execute("UPDATE miniapp_orders SET status='queued',error_message=NULL,finished_at=NULL,updated_at=CURRENT_TIMESTAMP WHERE id=?", (order_id,))
        conn.execute("""CREATE TABLE IF NOT EXISTS miniapp_order_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL,
            from_status TEXT, to_status TEXT NOT NULL, actor_telegram_id INTEGER,
            details TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.execute("""INSERT INTO miniapp_order_events
            (order_id,from_status,to_status,actor_telegram_id,details)
            VALUES(?,?,'queued',?,'admin_chat_retry')""",
            (order_id, previous_status, callback.from_user.id))
        if job:
            conn.execute("""UPDATE generation_jobs SET status='queued',attempts=0,next_run_at=0,
                locked_at=NULL,last_error=NULL,refund_done=0,updated_at=CURRENT_TIMESTAMP WHERE order_id=?""", (order_id,))
        else:
            conn.execute("INSERT INTO generation_jobs(order_id,payload,status,next_run_at) VALUES(?,?,'queued',0)",
                         (order_id, json.dumps({"order_id": order_id})))
    await callback.answer("Buyurtma navbatga qaytarildi.")
    await callback.message.answer(f"🔄 Buyurtma #{order_id} navbatga qo‘yildi.")


@router.message(F.text == "/cancel")
async def cancel_admin_state(message: Message, state: FSMContext) -> None:
    if await require_admin(message):
        await state.clear()
        await message.answer("Amal bekor qilindi.", reply_markup=_menu())
