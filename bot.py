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

from storage import (
    get_setting, get_topic, init_storage_schema, register_user,
    save_archived_file, set_setting, set_topic,
)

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


TEMPLATES = {
    "academic": "🎓 Akademik",
    "modern": "✨ Zamonaviy",
    "minimal": "📘 Minimal",
}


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
        init_storage_schema(conn)


def is_admin(user_id: int) -> bool:
    return bool(ADMIN_ID) and str(user_id) == ADMIN_ID


def slide_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="10 ta slayd", callback_data="slides:10"),
        InlineKeyboardButton(text="15 ta slayd", callback_data="slides:15"),
    ]])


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


def admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Statistika", callback_data="admin:stats")],
        [InlineKeyboardButton(text="🗄 Omborxona sozlash", callback_data="admin:storage")],
        [InlineKeyboardButton(text="📚 Saqlash bo‘limlari", callback_data="admin:topics")],
    ])


dp = Dispatcher(storage=MemoryStorage())


async def archive_text(bot: Bot, key: str, text: str) -> bool:
    with get_db() as conn:
        group_id = get_setting(conn, "storage_chat_id")
        thread_id = get_topic(conn, key)
    if not group_id:
        return False
    try:
        kwargs = {"chat_id": int(group_id), "text": text}
        if thread_id is not None:
            kwargs["message_thread_id"] = thread_id
        await bot.send_message(**kwargs)
        return True
    except Exception:
        logger.exception("Omborxonaga yozib bo‘lmadi: %s", key)
        return False


@dp.message(CommandStart())
async def start_handler(message: Message, state: FSMContext, bot: Bot) -> None:
    await state.clear()
    with get_db() as conn:
        known_user = conn.execute(
            "SELECT 1 FROM users WHERE telegram_id = ?", (message.from_user.id,)
        ).fetchone()
        register_user(conn, message.from_user)
    if not known_user:
        await archive_text(
            bot, "users",
            f"👤 Yangi foydalanuvchi ro‘yxatdan o‘tdi\\n"
            f"Telegram ID: {message.from_user.id}\\n"
            f"Username: @{message.from_user.username or 'yo‘q'}\\n"
            f"Ism: {message.from_user.full_name}",
        )
    await message.answer(
        "Assalomu alaykum! 👋\n\n"
        "<b>Tez Slayd</b> — talabalar uchun universal taqdimot yordamchisi.\n\n"
        "Yangi taqdimot yaratishni boshlaymizmi?",
        reply_markup=main_menu(),
    )


@dp.callback_query(F.data == "new:presentation")
async def new_presentation(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await state.clear()
    await state.set_state(PresentationForm.slide_count)
    await callback.message.answer("Nechta slaydli taqdimot kerak?", reply_markup=slide_keyboard())


@dp.callback_query(PresentationForm.slide_count, F.data.startswith("slides:"))
async def choose_slide_count(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    slide_count = int(callback.data.split(":", 1)[1])
    if slide_count not in (10, 15):
        await callback.message.answer("Slayd soni noto‘g‘ri. Qaytadan tanlang.")
        return
    await state.update_data(slide_count=slide_count)
    await state.set_state(PresentationForm.template)
    await callback.message.answer("Taqdimot dizaynini tanlang:", reply_markup=template_keyboard())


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
        "Taqdimot mavzusini yuboring.\n\nMasalan: <i>Sun’iy intellektning ta’limdagi o‘rni</i>"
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
        "Taqdimot muallifining ism-familiyasini yuboring. Agar kerak bo‘lmasa, o‘tkazib yuboring.",
        reply_markup=skip_keyboard(),
    )


@dp.message(PresentationForm.topic)
async def topic_not_text(message: Message) -> None:
    await message.answer("Iltimos, mavzuni matn ko‘rinishida yuboring.")


async def save_request(
    message: Message, state: FSMContext, author: str | None,
    user_id: int, username: str | None, bot: Bot,
) -> None:
    data = await state.get_data()
    with get_db() as conn:
        cursor = conn.execute(
            """
            INSERT INTO presentation_requests
            (telegram_id, username, slide_count, template_code, template_name, topic, author)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, username, data["slide_count"], data["template_code"],
             data["template_name"], data["topic"], author),
        )
        request_id = cursor.lastrowid
        conn.execute(
            """
            INSERT INTO users (telegram_id, username, presentations_count)
            VALUES (?, ?, 1)
            ON CONFLICT(telegram_id) DO UPDATE SET
                username = excluded.username,
                presentations_count = users.presentations_count + 1,
                last_seen_at = CURRENT_TIMESTAMP
            """,
            (user_id, username),
        )

    await state.clear()
    await message.answer(
        f"✅ <b>So‘rovingiz qabul qilindi!</b>\n\n"
        f"🆔 Raqam: <code>#{request_id}</code>\n"
        f"📄 Slaydlar: {data['slide_count']} ta\n"
        f"🎨 Dizayn: {data['template_name']}\n"
        f"📝 Mavzu: {data['topic']}\n"
        f"👤 Muallif: {author or 'Ko‘rsatilmagan'}\n\n"
        "Hozir taqdimot generatori sozlanmoqda. AI va PowerPoint shablonlari ulangach, "
        "shu so‘rov haqiqiy PPTX/PDF faylga aylantiriladi.",
        reply_markup=main_menu(),
    )
    archived = await archive_text(
        bot, "orders",
        f"📝 Yangi buyurtma #{request_id}\n"
        f"Telegram ID: {user_id}\nUsername: @{username or 'yo‘q'}\n"
        f"Slayd: {data['slide_count']}\nDizayn: {data['template_name']}\n"
        f"Mavzu: {data['topic']}\nMuallif: {author or 'ko‘rsatilmagan'}",
    )
    if not archived:
        logger.info("Buyurtma #%s omborxonaga yuborilmadi (ombor sozlanmagan yoki orders topic yo‘q).", request_id)


@dp.message(PresentationForm.author, F.text)
async def receive_author(message: Message, state: FSMContext, bot: Bot) -> None:
    author = message.text.strip()
    if len(author) > 120:
        await message.answer("Ism-familiya 120 belgidan oshmasin.")
        return
    await save_request(message, state, author or None, message.from_user.id, message.from_user.username, bot)


@dp.callback_query(PresentationForm.author, F.data == "author:skip")
async def skip_author(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    await callback.answer()
    await save_request(callback.message, state, None, callback.from_user.id, callback.from_user.username, bot)


@dp.message(PresentationForm.author)
async def author_not_text(message: Message) -> None:
    await message.answer("Ism-familiyani matn ko‘rinishida yuboring yoki o‘tkazib yuboring.")


@dp.message(Command("cancel"))
async def cancel_handler(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Joriy jarayon bekor qilindi.", reply_markup=main_menu())


@dp.message(Command("admin"))
async def admin_handler(message: Message) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("Bu buyruq faqat administrator uchun.")
        return
    await message.answer("🛠 <b>Tez Slayd — boshqaruv paneli</b>", reply_markup=admin_keyboard())


@dp.callback_query(F.data.startswith("admin:"))
async def admin_callbacks(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo‘q.", show_alert=True)
        return
    await callback.answer()
    if callback.data == "admin:stats":
        with get_db() as conn:
            users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            presentations = conn.execute("SELECT COUNT(*) FROM presentation_requests").fetchone()[0]
            archived = conn.execute("SELECT COUNT(*) FROM archived_files").fetchone()[0]
            top_users = conn.execute(
                "SELECT telegram_id, presentations_count FROM users "
                "ORDER BY presentations_count DESC LIMIT 5"
            ).fetchall()
        lines = [f"👥 Foydalanuvchilar: {users}", f"📄 Buyurtmalar: {presentations}",
                 f"📦 Arxivlangan fayllar: {archived}", "", "🏆 Faol foydalanuvchilar:"]
        lines += [f"• {row['telegram_id']} — {row['presentations_count']} ta"
                  for row in top_users]
        await callback.message.answer("\n".join(lines))
    elif callback.data == "admin:storage":
        with get_db() as conn:
            group_id = get_setting(conn, "storage_chat_id")
        status = f"Sozlangan guruh ID: <code>{group_id}</code>" if group_id else "Ombor guruhi hali ulanmagan."
        await callback.message.answer(
            "🗄 <b>Omborxonani ulash</b>\n\n"
            "1. Telegram’da yopiq superguruh yarating va Topics (Mavzular) funksiyasini yoqing.\n"
            "2. Botni guruhga qo‘shib, administrator qiling (xabar yuborish huquqi bilan).\n"
            "3. Guruh ichida /ombor buyrug‘ini yuboring.\n"
            "4. Har bir topic ichida /ombor_mavzu users kabi buyruq yuboring.\n\n"
            "Kerakli kalitlar: users, orders, presentations, templates, reports.\n\n"
            f"Holat: {status}"
        )
    elif callback.data == "admin:topics":
        with get_db() as conn:
            rows = conn.execute(
                "SELECT topic_key, topic_name, message_thread_id FROM storage_topics ORDER BY topic_key"
            ).fetchall()
        if not rows:
            await callback.message.answer("Hali topiclar ulanmagan. Har bir forum mavzusida /ombor_mavzu kalit buyrug‘ini yuboring.")
        else:
            await callback.message.answer(
                "📚 <b>Ulangan bo‘limlar</b>\n" +
                "\n".join(f"• {r['topic_name']} — <code>{r['message_thread_id']}</code> ({r['topic_key']})" for r in rows)
            )


@dp.message(Command("ombor"))
async def bind_storage_group(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    if message.chat.type not in ("group", "supergroup"):
        await message.answer("Bu buyruqni omborxona guruhining ichida yuboring.")
        return
    with get_db() as conn:
        set_setting(conn, "storage_chat_id", str(message.chat.id))
    await message.answer(
        "✅ Omborxona guruhi ulandi. Endi forumdagi har bir mavzu ichida "
        "/ombor_mavzu users (yoki orders, presentations, templates, reports) buyrug‘ini yuboring."
    )


@dp.message(Command("ombor_mavzu"))
async def bind_storage_topic(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    if message.chat.type not in ("group", "supergroup") or not message.message_thread_id:
        await message.answer("Bu buyruqni forum guruhidagi kerakli mavzu ichida yuboring.")
        return
    parts = (message.text or "").split(maxsplit=1)
    key = parts[1].strip().lower() if len(parts) > 1 else ""
    names = {
        "users": "Foydalanuvchilar",
        "orders": "Buyurtmalar",
        "presentations": "Taqdimotlar",
        "templates": "Shablonlar",
        "reports": "Hisobotlar",
    }
    if key not in names:
        await message.answer("Kalitlardan birini kiriting: users, orders, presentations, templates, reports")
        return
    with get_db() as conn:
        group_id = get_setting(conn, "storage_chat_id")
        if group_id != str(message.chat.id):
            await message.answer("Avval shu guruhda /ombor buyrug‘i bilan guruhni ulang.")
            return
        set_topic(conn, key, names[key], message.message_thread_id)
    await message.answer(f"✅ {names[key]} bo‘limi ulandi.")


@dp.message(Command("ombor_holat"))
async def storage_status(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    with get_db() as conn:
        group_id = get_setting(conn, "storage_chat_id")
        rows = conn.execute("SELECT topic_key FROM storage_topics ORDER BY topic_key").fetchall()
    await message.answer(
        f"Ombor guruhi: {group_id or 'ulanmagan'}\n"
        f"Bo‘limlar: {', '.join(r['topic_key'] for r in rows) or 'hali ulanmagan'}"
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
