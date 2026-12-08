"""Telegram entrypoints: Mini App launch and payment-receipt intake only.

All balance actions and all admin payment reviews happen in the Mini App.
The chat accepts a receipt only after a user opens a payment-specific deep link.
"""
from __future__ import annotations

import asyncio
import sqlite3
from html import escape

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    ReplyKeyboardRemove,
    WebAppInfo,
)

import main_bot
from src.billing import wallet

router = Router(name="miniapp_only")
MINIAPP_URL = main_bot.settings.miniapp_url or "https://tezkorslayd.alwaysdata.net/miniapp"


class ReceiptStates(StatesGroup):
    waiting_receipt = State()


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


@router.message(CommandStart())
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
            payment = await asyncio.to_thread(
                _get_payment, payment_id, user.id
            )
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
            "Balans faqat Admin Mini App’da tasdiqlangandan keyin to‘ldiriladi."
        )
        return

    await state.clear()
    await message.answer(
        "Menyu yangilandi.",
        reply_markup=ReplyKeyboardRemove(),
    )
    await message.answer(
        "👋 <b>Tez Slayd’ga xush kelibsiz!</b>\n\n"
        "Taqdimot yaratish, balans, to‘lov va buyurtmalar Mini App ichida boshqariladi.\n"
        "Chek rasmini esa faqat Mini App bergan to‘lov havolasi orqali shu chatga yuboring.",
        reply_markup=_miniapp_keyboard(),
    )


@router.message(ReceiptStates.waiting_receipt, F.photo)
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
    file_id = message.photo[-1].file_id
    file_unique_id = message.photo[-1].file_unique_id
    try:
        with main_bot._db_connection() as conn:
            wallet.ensure_wallet_schema(conn)
            if not conn.in_transaction:
                conn.execute("BEGIN IMMEDIATE")
            result = wallet.attach_receipt(
                conn, payment_id, user.id, file_id, file_unique_id
            )
    except sqlite3.Error:
        await message.answer("Chekni saqlashda xatolik. Iltimos, qayta urinib ko‘ring.")
        return

    if result == "submitted":
        await state.clear()
        await message.answer(
            "✅ Chekingiz qabul qilindi. Admin uni Mini App orqali tekshiradi. "
            "Tasdiqlangandan keyin balansingiz avtomatik to‘ldiriladi."
        )
    elif result == "expired":
        await state.clear()
        await message.answer("⏳ To‘lov so‘rovi muddati tugagan. Mini App’dan yangisini yarating.")
    elif result == "already_submitted":
        await state.clear()
        await message.answer("Bu to‘lov uchun chek avval yuborilgan. Admin ko‘rib chiqishini kuting.")
    elif result == "duplicate_receipt":
        await state.clear()
        await message.answer("Bu chek boshqa to‘lov so‘rovida ishlatilgan. Har bir to‘lov uchun alohida chek yuboring.")
    else:
        await state.clear()
        await message.answer("To‘lov topilmadi yoki ushbu to‘lov sizga tegishli emas.")


@router.message(ReceiptStates.waiting_receipt)
async def receipt_required(message: Message) -> None:
    await message.answer("Iltimos, to‘lov chekini rasm ko‘rinishida yuboring.")


@router.message(F.photo)
async def receipt_without_payment(message: Message) -> None:
    await message.answer(
        "Chek yuborish uchun avval Mini App’da balans to‘ldirish so‘rovini yarating "
        "va «Chek yuborish» havolasini oching."
    )


def _miniapp_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="🚀 Mini App’ni ochish",
            web_app=WebAppInfo(url=MINIAPP_URL),
        )
    ]])


async def _remove_legacy_keyboard(message: Message) -> None:
    await message.answer("Eski menyu yangilandi.", reply_markup=ReplyKeyboardRemove())


@router.message(F.text.in_({
    "📱 Mini App",
    "🛠 Admin panel",
    "📑 Mening taqdimotlarim",
    "👤 Profilim",
}))
async def legacy_menu_fallback(message: Message) -> None:
    await _remove_legacy_keyboard(message)
    await message.answer(
        "Bu bo‘lim Mini App ichida mavjud. Kerakli bo‘limni ilova menyusidan tanlang.",
        reply_markup=_miniapp_keyboard(),
    )


@router.message(lambda message: message.text and (
    message.text.strip().lower() in {"/help", "yordam", "ℹ️ yordam", "ℹ yordam"}
))
async def help_miniapp(message: Message) -> None:
    await _remove_legacy_keyboard(message)
    await message.answer(
        "<b>Tez Slayd yordam</b>\\n\\n"
        "Taqdimot yaratish, balans, to‘lov so‘rovi va admin tasdiqlashi Mini App ichida.\\n"
        "Chek rasmi faqat to‘lovga bog‘langan maxsus havola orqali chatga yuboriladi.",
        reply_markup=_miniapp_keyboard(),
    )
