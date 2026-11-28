"""Basic user-facing Telegram commands."""

from html import escape

from aiogram import Router
from aiogram.filters import Command, CommandStart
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
        "🎓 <b>Tez Slayd Bot</b>ga xush kelibsiz!\n\n"
        "Bu bot sun’iy intellekt yordamida professional PowerPoint "
        "taqdimotlar tayyorlaydi.\n\n"
        "📌 Mavzuni kiriting, slayd sonini tanlang — tayyor <b>.pptx</b> faylingiz yuboriladi.\n\n"
        "▶️ Slayd yaratish: /create\n"
        "💰 Balans: /balance\n"
        "📜 Tranzaksiyalar: /transactions\n"
        "❓ Yordam: /help"
    )


@router.message(Command("help"))
async def help_handler(message: Message) -> None:
    await message.answer(
        "<b>Tez Slayd Bot — yordam</b>\n\n"
        "/start — botni boshlash\n"
        "/create — yangi taqdimot yaratish\n"
        "/help — yordam ma’lumoti\n\n"
        "<b>Qanday ishlaydi?</b>\n"
        "1. /create buyrug’ini yuboring\n"
        "2. Taqdimot mavzusini yozing\n"
        "3. Slaydlar sonini tanlang\n"
        "4. Tasdiqlang — bot .pptx faylni yuboradi ✅"
    )
