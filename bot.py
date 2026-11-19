import asyncio
import logging
import os
import sqlite3
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = os.getenv("ADMIN_ID", "").strip()
DB_PATH = BASE_DIR / "data" / "tez_slayd.sqlite3"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("tez-slayd")


class PresentationForm(StatesGroup):
    slide_count = State()
    template = State()
    topic = State()
    author = State()


def get_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS presentation_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER NOT NULL,
                username TEXT,
                slide_count INTEGER NOT NULL,
                template_code TEXT NOT NULL,
                template_name TEXT NOT NULL,
                topic TEXT NOT NULL,
                author TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def slide_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="10 ta slayd", callback_data="slides:10"),
            InlineKeyboardButton(text="15 ta slayd", callback_data="slides:15"),
        ]
    ])


TEMPLATES = {
    "academic": "🎓 Akademik",
    "modern": "✨ Zamonaviy",
    "minimal": "📘 Minimal",
}


def template_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=name, callback_data=f"template:{code}")]
        for code, name in TEMPLATES.items()
    ])


def skip_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="O‘tkazib yuborish", callback_data="author:skip")]
    ])


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Yangi taqdimot", callback_data="new:presentation")]
    ])


dp = Dispatcher(storage=MemoryStorage())


@dp.message(CommandStart())
async def start_handler(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "Assalomu alaykum! 👋\n\n"
        "<b>Tez Slayd</b> — o‘quv va ilmiy mavzularda PowerPoint taqdimot tayyorlash yordamchisi.\n\n"
        "Yangi taqdimot yaratishni boshlaymizmi?",
        reply_markup=main_menu(),
    )


@dp.callback_query(F.data == "new:presentation")
async def new_presentation(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await state.clear()
    await state.set_state(PresentationForm.slide_count)
    await callback.message.answer(
        "Nechta slaydli taqdimot kerak?",
        reply_markup=slide_keyboard(),
    )


@dp.callback_query(PresentationForm.slide_count, F.data.startswith("slides:"))
async def choose_slide_count(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    slide_count = int(callback.data.split(":", 1)[1])
    if slide_count not in (10, 15):
        await callback.message.answer("Slayd soni noto‘g‘ri. Qaytadan tanlang.")
        return
    await state.update_data(slide_count=slide_count)
    await state.set_state(PresentationForm.template)
    await callback.message.answer(
        "Taqdimot dizaynini tanlang:",
        reply_markup=template_keyboard(),
    )


@dp.callback_query(PresentationForm.template, F.data.startswith("template:"))
async def choose_template(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    code = callback.data.split(":", 1)[1]
    if code not in TEMPLATES:
        await callback.message.answer("Dizayn topilmadi. Qaytadan tanlang.")
        return
    await state.update_data(template_code=code, template_name=TEMPLATES[code])
    await state.set_state(PresentationForm.topic)
    await callback.message.answer(
        "Taqdimot mavzusini yuboring.\n\n"
        "Masalan: <i>Sun’iy intellektning ta’limdagi o‘rni</i>"
    )


@dp.message(PresentationForm.topic, F.text)
async def receive_topic(message: Message, state: FSMContext) -> None:
    topic = message.text.strip()
    if len(topic) < 3:
        await message.answer("Mavzuni biroz batafsilroq yozing.")
        return
    if len(topic) > 1000:
        await message.answer("Mavzu 1000 belgidan oshmasin. Qisqartirib yuboring.")
        return
    await state.update_data(topic=topic)
    await state.set_state(PresentationForm.author)
    await message.answer(
        "Taqdimot muallifining ism-familiyasini yuboring.\n"
        "Agar kerak bo‘lmasa, o‘tkazib yuboring.",
        reply_markup=skip_keyboard(),
    )


@dp.message(PresentationForm.topic)
async def topic_not_text(message: Message) -> None:
    await message.answer("Iltimos, mavzuni matn ko‘rinishida yuboring.")


async def save_request(message: Message, state: FSMContext, author: str | None, user_id: int, username: str | None) -> None:
    data = await state.get_data()
    with get_db() as conn:
        cursor = conn.execute(
            """
            INSERT INTO presentation_requests
            (telegram_id, username, slide_count, template_code, template_name, topic, author)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                username,
                data["slide_count"],
                data["template_code"],
                data["template_name"],
                data["topic"],
                author,
            ),
        )
        request_id = cursor.lastrowid

    await state.clear()
    await message.answer(
        f"✅ <b>So‘rovingiz qabul qilindi!</b>\n\n"
        f"🆔 Raqam: <code>#{request_id}</code>\n"
        f"📄 Slaydlar: {data['slide_count']} ta\n"
        f"🎨 Dizayn: {data['template_name']}\n"
        f"📝 Mavzu: {data['topic']}\n"
        f"👤 Muallif: {author or 'Ko‘rsatilmagan'}\n\n"
        "Hozir taqdimot generatori sozlanmoqda. AI va PowerPoint shablonlari ulangach, "
        "shu so‘rovni haqiqiy PPTX/PDF faylga aylantirish imkoniyati ishga tushadi.",
        reply_markup=main_menu(),
    )


@dp.message(PresentationForm.author, F.text)
async def receive_author(message: Message, state: FSMContext) -> None:
    author = message.text.strip()
    if len(author) > 120:
        await message.answer("Ism-familiya 120 belgidan oshmasin.")
        return
    await save_request(message, state, author or None, message.from_user.id, message.from_user.username)


@dp.callback_query(PresentationForm.author, F.data == "author:skip")
async def skip_author(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await save_request(callback.message, state, None, callback.from_user.id, callback.from_user.username)


@dp.message(PresentationForm.author)
async def author_not_text(message: Message) -> None:
    await message.answer("Ism-familiyani matn ko‘rinishida yuboring yoki o‘tkazib yuboring.")


@dp.message(Command("cancel"))
async def cancel_handler(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Joriy jarayon bekor qilindi.", reply_markup=main_menu())


@dp.message(Command("admin"))
async def admin_handler(message: Message) -> None:
    if not ADMIN_ID or str(message.from_user.id) != ADMIN_ID:
        await message.answer("Bu buyruq faqat administrator uchun.")
        return
    with get_db() as conn:
        total = conn.execute("SELECT COUNT(*) FROM presentation_requests").fetchone()[0]
        pending = conn.execute(
            "SELECT COUNT(*) FROM presentation_requests WHERE status = 'pending'"
        ).fetchone()[0]
    await message.answer(
        f"📊 <b>Tez Slayd statistikasi</b>\n"
        f"Jami so‘rovlar: {total}\n"
        f"Kutilayotgan: {pending}"
    )


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN .env faylida ko‘rsatilmagan.")
    init_db()
    bot = Bot(token=BOT_TOKEN)
    logger.info("Tez Slayd bot ishga tushmoqda...")
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot to‘xtatildi.")
