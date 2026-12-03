"""Telegram chat entrypoints: presentation creation is available in the Mini App only.

No chat creation command or Mini App reply-keyboard button is exposed.
Legacy presentation/payment code and database records remain untouched.
"""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message

import main_bot

router = Router(name="miniapp_only")
MINIAPP_URL = "https://tez-slayd-bot.alwaysdata.net/miniapp"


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
        "👋 <b>Tez Slayd’ga xush kelibsiz!</b>\\n\\n"
        "Taqdimot yaratish va buyurtmalarni boshqarish Telegram chatida emas, "
        "Mini App orqali amalga oshiriladi.\\n\\n"
        f"🌐 <a href=\"{MINIAPP_URL}\">Tez Slayd Mini App</a>"
    )


@router.message(lambda message: message.text and message.text.strip().lower() in {"/help", "yordam"})
async def help_miniapp(message: Message) -> None:
    await message.answer(
        "<b>Tez Slayd yordam</b>\\n\\n"
        "Taqdimot yaratish, balans, to‘lovlar va buyurtmalar holati Mini App ichida.\\n"
        f"🌐 <a href=\"{MINIAPP_URL}\">Tez Slayd Mini App</a>"
    )
