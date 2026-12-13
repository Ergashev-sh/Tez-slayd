"""Telegram chat entrypoints: persistent menu, Mini App launch and payment receipts."""
from __future__ import annotations

import asyncio
import sqlite3
from html import escape

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.filters import StateFilter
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
from src.bot import admin_chat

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
    await _show_app(
        message,
        "👋 <b>Tez Slayd’ga xush kelibsiz!</b>\n\n"
        "Taqdimot yaratish, buyurtmalar, balans va profil menyu orqali ochiladi.",
    )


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
@router.message(F.text.in_({"❓ Yordam", "ℹ️ yordam", "ℹ yordam", "yordam"}), F.chat.type == "private")
async def help_miniapp(message: Message) -> None:
    await _show_app(
        message,
        "<b>Tez Slayd yordam</b>\n\n"
        "Taqdimot yaratish, balans, buyurtmalar va profil Mini App ichida. "
        "Chek rasmi faqat to‘lovga bog‘langan maxsus havola orqali yuboriladi.",
    )


@router.message(Command("menu", "app", "profile", "presentations"), F.chat.type == "private")
@router.message(F.chat.type == "private", F.text.in_({
    "📱 Mini App", "📑 Mening taqdimotlarim", "👤 Profilim", "💰 Balans",
}))
async def open_miniapp_menu(message: Message) -> None:
    choice = (message.text or "").strip()
    replies = {
        "💰 Balans": "<b>💰 Balansingiz</b>\n\nMini App’ning «Balans» bo‘limida joriy mablag‘ingizni ko‘ring, hisobni to‘ldiring va to‘lov cheki holatini kuzating.",
        "📑 Mening taqdimotlarim": "<b>📑 Taqdimot buyurtmalari</b>\n\nMini App’da buyurtmalaringiz holatini, tayyor fayllarni va yuborilgan taqdimotlarni ko‘rishingiz mumkin.",
        "👤 Profilim": "<b>👤 Profil</b>\n\nMini App profilida Telegram hisobingiz, balansingiz va buyurtma ma’lumotlaringizni ko‘ring.",
        "📱 Mini App": "<b>🚀 Tez Slayd Mini App</b>\n\nMavzuni kiriting, shablon va slayd sonini tanlang — taqdimot tayyor bo‘lgach shu bot chatiga yuboriladi.",
    }
    await _show_app(message, replies.get(choice, replies["📱 Mini App"]))


@router.message(Command("admin"), F.chat.type == "private")
@router.message(F.text == "🛠 Admin panel", F.chat.type == "private")
async def open_admin_menu(message: Message) -> None:
    user = message.from_user
    if user is None or (main_bot.settings.admin_id != user.id and not await admin_chat.is_admin(user.id)):
        await message.answer("Bu bo‘lim faqat administrator uchun.")
        return
    await admin_chat.show_admin_menu(message)
