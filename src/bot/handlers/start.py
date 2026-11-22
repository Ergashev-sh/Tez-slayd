"""Basic user-facing Telegram commands."""

from html import escape

from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message

from src.database.db import upsert_user

router = Router(name="basic_commands")


@router.message(CommandStart())
async def start_handler(message: Message) -> None:
    user = message.from_user
    if user is None:
        await message.answer("Foydalanuvchi ma’lumotini aniqlab bo‘lmadi.")
        return

    upsert_user(
        telegram_id=user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
    )

    first_name = escape(user.first_name or "foydalanuvchi")
    await message.answer(
        f"Assalomu alaykum, <b>{first_name}!</b>\n\n"
        "🎓 <b>Tez Slayd Bot</b>ga xush kelibsiz!\n"
        "Sun’iy intellekt yordamida professional taqdimotlar "
        "yaratish xizmati tez orada ishga tushadi."
    )
