"""Telegram chat entrypoints: presentation creation is Mini App only.

Legacy presentation/payment code and database records are intentionally retained,
but are no longer registered in the production webhook dispatcher.
"""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

import main_bot

router = Router(name="miniapp_only")
MINIAPP_URL = "https://tez-slayd-bot.alwaysdata.net/miniapp"

OPEN_APP_KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🚀 Mini App’ni ochish", web_app=WebAppInfo(url=MINIAPP_URL))]
    ],
    resize_keyboard=True,
    is_persistent=True,
    input_field_placeholder="Mini App’ni oching",
)


async def _remember_user(message: Message) -> None:
    user = message.from_user
    if user is None:
        return
    await __import__("asyncio").to_thread(
        main_bot.upsert_user,
        telegram_id=user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
    )


@router.message(CommandStart())
async def start_miniapp(message: Message) -> None:
    await _remember_user(message)
    await message.answer(
        "👋 <b>Tez Slayd’ga xush kelibsiz!</b>\n\n"
        "Taqdimot yaratish, dizayn tanlash va buyurtmalarni boshqarish "
        "faqat Mini App orqali amalga oshiriladi.\n\n"
        "Quyidagi tugmani bosing:",
        reply_markup=OPEN_APP_KEYBOARD,
    )


@router.message(Command("create"))
async def create_redirect(message: Message) -> None:
    await message.answer(
        "📝 Slayd yaratish endi faqat Mini App orqali amalga oshiriladi. "
        "Mini App’ni ochib, yangi taqdimot yarating.",
        reply_markup=OPEN_APP_KEYBOARD,
    )


@router.message(Command("help"))
async def help_miniapp(message: Message) -> None:
    await message.answer(
        "<b>Tez Slayd yordam</b>\n\n"
        "🚀 Taqdimot yaratish — Mini App ichida.\n"
        "💰 Balans va to‘lovlar — Mini App ichida.\n"
        "📂 Buyurtmalar holati — Mini App ichida.\n\n"
        "Mini App’ni ochish uchun quyidagi tugmani bosing.",
        reply_markup=OPEN_APP_KEYBOARD,
    )


@router.message(lambda message: message.text == "🚀 Mini App’ni ochish")
async def open_miniapp(message: Message) -> None:
    await message.answer(
        "Mini App’ni ochish uchun quyidagi havolani bosing:",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🚀 Mini App’ni ochish", url=MINIAPP_URL)]
            ]
        ),
    )
