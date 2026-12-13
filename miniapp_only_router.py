"""Telegram chat entrypoints: persistent menu, Mini App launch and payment receipts."""
from __future__ import annotations

import asyncio
import logging
import sqlite3
from datetime import datetime
from html import escape

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.filters import StateFilter
from aiogram.types import CallbackQuery
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

import main_bot
from src.billing import wallet
from src.bot import admin_chat, presentation_storage

log = logging.getLogger("tez-slayd.chat")
router = Router(name="miniapp_only")
router.include_router(admin_chat.router)
MINIAPP_URL = main_bot.settings.miniapp_url or "https://tezkorslayd.alwaysdata.net/miniapp"


class ReceiptStates(StatesGroup):
    waiting_receipt = State()


def _menu_keyboard(is_admin: bool = False) -> ReplyKeyboardMarkup:
    """Keep familiar chat buttons visible; each opens the real Mini App entrypoint."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📱 Mini App"), KeyboardButton(text="📑 Mening taqdimotlarim")],
            [KeyboardButton(text="👤 Profilim"), KeyboardButton(text="💰 Balans")],
            ([KeyboardButton(text="🛠 Admin panel"), KeyboardButton(text="❓ Yordam")]
             if is_admin else [KeyboardButton(text="❓ Yordam")]),
        ],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Kerakli bo‘limni tanlang",
    )


def _miniapp_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="🚀 Mini App’ni ochish",
            web_app=WebAppInfo(url=MINIAPP_URL),
        )
    ]])


def _get_payment(payment_id: str, telegram_id: int):
    with main_bot._db_connection() as conn:
        wallet.ensure_wallet_schema(conn)
        return conn.execute(
            """SELECT payment_id, amount_uzs, status, expires_at
               FROM manual_payments WHERE payment_id=? AND telegram_id=?""",
            (payment_id, telegram_id),
        ).fetchone()


async def _remember_user(message: Message) -> None:
    user = message.from_user
    if user is None:
        return
    await asyncio.to_thread(
        main_bot.upsert_user,
        telegram_id=user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
    )


async def _show_app(message: Message, text: str) -> None:
    is_admin = await admin_chat.is_admin(message.from_user.id if message.from_user else None)
    await message.answer(text, reply_markup=_menu_keyboard(is_admin))
    await message.answer(
        "Kerakli bo‘limni Mini App ichidan tanlang:",
        reply_markup=_miniapp_keyboard(),
    )






def _ensure_user_orders_schema(conn) -> None:
    from miniapp_routes import _ensure_orders_table
    _ensure_orders_table(conn)
    presentation_storage.ensure_schema(conn)


def _user_snapshot(telegram_id: int) -> dict:
    with main_bot._db_connection() as conn:
        wallet.ensure_wallet_schema(conn)
        _ensure_user_orders_schema(conn)
        user = conn.execute(
            "SELECT telegram_id,first_name,last_name,balance_uzs,presentations_count FROM users WHERE telegram_id=?",
            (telegram_id,),
        ).fetchone()
        if user is None:
            raise ValueError("Foydalanuvchi topilmadi.")
        total = conn.execute(
            "SELECT COUNT(*) n FROM miniapp_orders WHERE telegram_id=? AND status='sent'",
            (telegram_id,),
        ).fetchone()["n"]
        settings = {r["setting_key"]: r["setting_value"] for r in conn.execute(
            "SELECT setting_key,setting_value FROM app_settings WHERE setting_key IN ('base_price_uzs','extra_slide_uzs')"
        )}
        has_subscriptions = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='subscriptions'"
        ).fetchone()
        subscription = None
        if has_subscriptions:
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(subscriptions)")}
            if {"telegram_id", "status"}.issubset(cols):
                subscription = conn.execute(
                    "SELECT status FROM subscriptions WHERE telegram_id=? ORDER BY rowid DESC LIMIT 1",
                    (telegram_id,),
                ).fetchone()
    return {
        "user": dict(user), "total_presentations": int(total),
        "base_price": int(settings.get("base_price_uzs") or 0),
        "subscription": str(subscription["status"]) if subscription else "Obuna ulanmagan",
    }


def _topup_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="💳 Balansni to‘ldirish", web_app=WebAppInfo(url=MINIAPP_URL))
    ]])


async def _show_presentations(message: Message) -> None:
    user = message.from_user
    if user is None:
        return
    with main_bot._db_connection() as conn:
        _ensure_user_orders_schema(conn)
        rows = conn.execute(
            """SELECT id,topic,slide_count,template_name,created_at
               FROM miniapp_orders WHERE telegram_id=? AND status='sent'
               ORDER BY id DESC LIMIT 10""", (user.id,),
        ).fetchall()
    if not rows:
        await message.answer("📑 Hozircha tayyor taqdimotlaringiz yo‘q. Yangi buyurtma uchun Mini App’ni oching.",
                             reply_markup=_miniapp_keyboard())
        return
    for row in rows:
        try:
            date_text = datetime.fromisoformat(str(row["created_at"]).replace("Z", "+00:00")).strftime("%d.%m.%Y")
        except (TypeError, ValueError):
            date_text = str(row["created_at"] or "—")[:10]
        await message.answer(
            f"📑 <b>{escape(str(row['topic'])[:150])}</b>\n"
            f"📊 {int(row['slide_count'])} slayd | 🎨 {escape(str(row['template_name']))}\n"
            f"🗓 {escape(date_text)}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="📥 Yuklab olish", callback_data=f"pres:download:{int(row['id'])}")
            ]]),
        )


@router.callback_query(F.data.startswith("pres:download:"))
async def download_presentation(callback: CallbackQuery) -> None:
    user = callback.from_user
    if user is None:
        await callback.answer("Foydalanuvchi aniqlanmadi.", show_alert=True)
        return
    try:
        order_id = int(callback.data.rsplit(":", 1)[1])
    except (ValueError, AttributeError):
        await callback.answer("Buyurtma identifikatori noto‘g‘ri.", show_alert=True)
        return
    with main_bot._db_connection() as conn:
        _ensure_user_orders_schema(conn)
        row = conn.execute(
            """SELECT id,telegram_id,topic,slide_count,template_id,template_name,
                      tg_file_id,slides_json,theme_id
               FROM miniapp_orders WHERE id=? AND telegram_id=? AND status='sent'""",
            (order_id, user.id),
        ).fetchone()
    if row is None:
        await callback.answer("Taqdimot topilmadi yoki sizga tegishli emas.", show_alert=True)
        return
    await callback.answer("Fayl tayyorlanmoqda…")
    caption = (f"📑 <b>{escape(str(row['topic']))}</b>\n"
               f"📊 {int(row['slide_count'])} slayd | 🎨 {escape(str(row['template_name']))}")
    file_id = str(row["tg_file_id"] or "").strip()
    if file_id:
        try:
            await presentation_storage.deliver_by_file_id(callback.bot, user.id, file_id, caption)
            return
        except Exception:
            log.warning("Telegram file_id invalid; rebuilding presentation order=%s", order_id)
    try:
        slides = presentation_storage.decode_slides(row["slides_json"])
        theme_id = str(row["theme_id"] or row["template_id"])
        from src.export.pptx_native import build_editable_pptx
        pptx_bytes = build_editable_pptx(slides, theme_id, str(row["topic"]))
        with main_bot._db_connection() as conn:
            chat_id, thread_id = presentation_storage.storage_target(conn)
        filename = "".join(ch for ch in str(row["topic"]) if ch.isalnum() or ch in " _-")[:48].strip() or "Taqdimot"
        archived = await presentation_storage.archive_presentation(
            callback.bot, chat_id, thread_id, pptx_bytes, f"{filename}.pptx",
            f"📦 <b>Qayta tiklangan buyurtma #{order_id}</b>\n"
            f"📌 {escape(str(row['topic']))}\n👤 <code>{user.id}</code>",
        )
        with main_bot._db_connection() as conn:
            conn.execute(
                "UPDATE miniapp_orders SET tg_file_id=?,storage_msg_id=?,slides_json=?,theme_id=? WHERE id=?",
                (archived["file_id"], archived["message_id"],
                 presentation_storage.encode_slides(slides), theme_id, order_id),
            )
        await presentation_storage.deliver_by_file_id(callback.bot, user.id, archived["file_id"], caption)
    except Exception:
        log.exception("Presentation fallback failed: order_id=%s", order_id)
        await callback.bot.send_message(user.id, "❌ Faylni qayta tayyorlash imkoni bo‘lmadi. Keyinroq urinib ko‘ring.")


async def _show_balance(message: Message) -> None:
    if message.from_user is None:
        return
    data = await asyncio.to_thread(_user_snapshot, message.from_user.id)
    balance, price = int(data["user"]["balance_uzs"] or 0), data["base_price"]
    price_text = f"{price:,} so‘m".replace(",", " ") if price > 0 else "Admin tomonidan belgilanmagan"
    await message.answer(
        f"💰 <b>Balansingiz</b>\n\nHisobingiz: <b>{balance:,} so‘m</b>\n"
        f"10 slaydli taqdimot: <b>{price_text}</b>".replace(",", " "),
        reply_markup=_topup_keyboard(),
    )


async def _show_profile(message: Message) -> None:
    user = message.from_user
    if user is None:
        return
    data = await asyncio.to_thread(_user_snapshot, user.id)
    record = data["user"]
    name = " ".join(x for x in (record["first_name"], record["last_name"]) if x) or user.full_name
    await message.answer(
        "👤 <b>Profilim</b>\n\n"
        f"Ism: <b>{escape(name)}</b>\nTelegram ID: <code>{user.id}</code>\n"
        f"Balans: <b>{int(record['balance_uzs'] or 0):,} so‘m</b>\n"
        f"Yaratilgan taqdimotlar: <b>{data['total_presentations']}</b>\n"
        f"Tarif/obuna: <b>{escape(data['subscription'])}</b>".replace(",", " "),
    )


@router.message(CommandStart(), F.chat.type == "private")
async def start_miniapp(message: Message, state: FSMContext) -> None:
    await _remember_user(message)
    payload = (message.text or "").partition(" ")[2].strip()
    if payload.startswith("receipt_"):
        payment_id = payload.removeprefix("receipt_").strip()
        user = message.from_user
        if user is None or not payment_id or len(payment_id) > 80:
            await message.answer("To‘lov havolasi noto‘g‘ri. Mini App orqali qayta urinib ko‘ring.")
            return
        try:
            payment = await asyncio.to_thread(_get_payment, payment_id, user.id)
        except sqlite3.Error:
            await message.answer("To‘lov ma’lumotini tekshirishda xatolik. Keyinroq urinib ko‘ring.")
            return
        if payment is None:
            await message.answer("Bu to‘lov sizga tegishli emas yoki topilmadi.")
            return
        if payment["status"] != "awaiting_receipt":
            await message.answer("Bu to‘lov uchun chek allaqachon yuborilgan yoki so‘rov yopilgan.")
            return
        await state.set_state(ReceiptStates.waiting_receipt)
        await state.update_data(payment_id=payment_id)
        await message.answer(
            "<b>Chekni yuborish</b>\n\n"
            f"🆔 To‘lov ID: <code>{escape(payment_id)}</code>\n"
            f"💰 Summa: <b>{int(payment['amount_uzs']):,} so‘m</b>\n\n"
            "Iltimos, aynan shu to‘lov uchun chek rasmini yuboring. "
            "Balans Admin chat paneli yoki Mini App orqali tasdiqlangandan keyin to‘ldiriladi.",
            reply_markup=_menu_keyboard(await admin_chat.is_admin(user.id)),
        )
        return

    await state.clear()
    user = message.from_user
    balance = 0
    if user is not None:
        try:
            snapshot = await asyncio.to_thread(_user_snapshot, user.id)
            balance = int(snapshot["user"]["balance_uzs"] or 0)
        except (ValueError, sqlite3.Error):
            pass
    name = escape(user.first_name if user and user.first_name else "do‘stim")
    is_admin = await admin_chat.is_admin(user.id if user else None)
    await message.answer(
        f"👋 <b>Assalomu alaykum, {name}!</b>\n\n"
        "🚀 <b>Tez Slayd</b> — o‘qish va ish uchun taqdimotlar.\n"
        "• 10–25 slaydli tayyor PowerPoint (.pptx)\n"
        "• 16+ zamonaviy dizayn shablonlari\n"
        "• Mini App muharririda slaydlarni tahrirlash\n\n"
        f"💰 Joriy balans: <b>{balance:,} so‘m</b>".replace(",", " "),
        reply_markup=_miniapp_keyboard(),
    )
    await message.answer("👇 Kerakli bo‘limni tanlang:", reply_markup=_menu_keyboard(is_admin))

@router.message(ReceiptStates.waiting_receipt, F.photo, F.chat.type == "private")
async def receive_topup_receipt(message: Message, state: FSMContext) -> None:
    user = message.from_user
    if user is None or not message.photo:
        return
    data = await state.get_data()
    payment_id = str(data.get("payment_id") or "")
    if not payment_id:
        await state.clear()
        await message.answer("To‘lov ID topilmadi. Mini App’dan yangi to‘lov so‘rovi yarating.")
        return
    photo = message.photo[-1]
    try:
        with main_bot._db_connection() as conn:
            wallet.ensure_wallet_schema(conn)
            if not conn.in_transaction:
                conn.execute("BEGIN IMMEDIATE")
            result = wallet.attach_receipt(
                conn, payment_id, user.id, photo.file_id, photo.file_unique_id
            )
    except sqlite3.Error:
        await message.answer("Chekni saqlashda xatolik. Iltimos, qayta urinib ko‘ring.")
        return

    messages = {
        "submitted": "✅ Chekingiz qabul qilindi. Admin uni chat paneli yoki Mini App orqali tekshiradi.",
        "expired": "⏳ To‘lov so‘rovi muddati tugagan. Mini App’dan yangisini yarating.",
        "already_submitted": "Bu to‘lov uchun chek avval yuborilgan. Admin ko‘rib chiqishini kuting.",
        "duplicate_receipt": "Bu chek boshqa to‘lov so‘rovida ishlatilgan.",
    }
    await state.clear()
    await message.answer(messages.get(result, "To‘lov topilmadi yoki ushbu to‘lov sizga tegishli emas."))
    if result == "submitted":
        await admin_chat.notify_receipt(message.bot, payment_id, user.id, photo.file_id)


@router.message(ReceiptStates.waiting_receipt, F.chat.type == "private")
async def receipt_required(message: Message) -> None:
    await message.answer("Iltimos, to‘lov chekini rasm ko‘rinishida yuboring.")


@router.message(F.photo, StateFilter(None), F.chat.type == "private")
async def receipt_without_payment(message: Message) -> None:
    await message.answer(
        "Chek yuborish uchun avval Mini App’da balans to‘ldirish so‘rovini yarating "
        "va «Chek yuborish» havolasini oching."
    )


@router.message(Command("help"), F.chat.type == "private")
@router.message(F.chat.type == "private", F.text.in_({"❓ Yordam", "ℹ️ yordam", "ℹ yordam", "yordam"}), F.chat.type == "private")
async def help_miniapp(message: Message) -> None:
    await message.answer(
        "<b>❓ Tez Slayd — foydalanish yo‘riqnomasi</b>\n\n"
        "1. 🚀 Mini App’ni oching va mavzuni kiriting.\n"
        "2. 🎨 Dizayn shablonini va slaydlar sonini tanlang.\n"
        "3. ✏️ Preview’da matnlarni tahrirlang va tasdiqlang.\n"
        "4. 💰 Balans yetarli bo‘lmasa, «Balans» bo‘limidan hisobni to‘ldiring; "
        "to‘lovdan keyin chek rasmini maxsus havola orqali yuboring.\n"
        "5. 📥 Tayyor .pptx fayl chatga keladi; «Mening taqdimotlarim» orqali qayta yuklab olasiz.",
        reply_markup=_menu_keyboard(await admin_chat.is_admin(message.from_user.id if message.from_user else None)),
    )


@router.message(F.text == "📑 Mening taqdimotlarim")
@router.message(Command("presentations"))
async def my_presentations(message: Message) -> None:
    await _show_presentations(message)


@router.message(F.text == "💰 Balans")
@router.message(Command("balance"))
async def balance_menu(message: Message) -> None:
    await _show_balance(message)


@router.message(F.text == "👤 Profilim")
@router.message(Command("profile"))
async def profile_menu(message: Message) -> None:
    await _show_profile(message)


@router.message(Command("menu", "app", "profile", "presentations"), F.chat.type == "private")
@router.message(F.text == "📱 Mini App")
async def open_miniapp_menu(message: Message) -> None:
    await _show_app(message, "🚀 Taqdimot yaratish va tahrirlash uchun Mini App’ni oching.")


@router.message(Command("admin"), F.chat.type == "private")
@router.message(F.text == "🛠 Admin panel", F.chat.type == "private")
async def open_admin_menu(message: Message) -> None:
    user = message.from_user
    if user is None or (main_bot.settings.admin_id != user.id and not await admin_chat.is_admin(user.id)):
        await message.answer("Bu bo‘lim faqat administrator uchun.")
        return
    await admin_chat.show_admin_menu(message)
