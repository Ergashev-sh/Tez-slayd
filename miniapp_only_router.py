"""Telegram entrypoints for the Mini App and manual balance top-ups.

Chat-based presentation creation is intentionally disabled. Users can open the
Mini App and submit balance top-ups with a receipt; admins review those receipts.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from html import escape

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

import main_bot

router = Router(name="miniapp_only")
MINIAPP_URL = "https://tez-slayd-bot.alwaysdata.net/miniapp"
MIN_TOPUP_UZS = 5000


class TopupStates(StatesGroup):
    waiting_amount = State()
    waiting_receipt = State()


def _topup_connection():
    return main_bot._db_connection()


def _ensure_topups_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS miniapp_topups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER NOT NULL,
            amount_uzs INTEGER NOT NULL,
            receipt_file_id TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            reviewed_by INTEGER,
            reviewed_at TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_miniapp_topups_status ON miniapp_topups(status, id)"
    )


def _admin_ids() -> list[int]:
    ids: set[int] = set()
    if main_bot.settings.admin_id:
        ids.add(int(main_bot.settings.admin_id))
    with _topup_connection() as conn:
        try:
            rows = conn.execute("SELECT telegram_id FROM admins").fetchall()
            ids.update(int(row["telegram_id"]) for row in rows)
        except sqlite3.Error:
            pass
    return sorted(ids)


def _is_admin(telegram_id: int) -> bool:
    return telegram_id in _admin_ids()


def _review_keyboard(topup_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"topup:approve:{topup_id}"),
        InlineKeyboardButton(text="❌ Rad etish", callback_data=f"topup:reject:{topup_id}"),
    ]])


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
async def start_miniapp(message: Message, state: FSMContext) -> None:
    await _remember_user(message)
    payload = (message.text or "").partition(" ")[2].strip().lower()
    if payload == "topup":
        await state.set_state(TopupStates.waiting_amount)
        card = "".join(ch for ch in main_bot.settings.card_number if ch.isdigit())
        if len(card) < 12 or set(card) == {"0"}:
            await message.answer("To‘lov rekvizitlari hozircha sozlanmagan. Iltimos, admin bilan bog‘laning.")
            return
        formatted_card = " ".join(card[i:i + 4] for i in range(0, len(card), 4))
        await message.answer(
            "<b>💳 Balansni to‘ldirish</b>\n\n"
            f"🏦 Karta: <code>{escape(formatted_card)}</code>\n"
            f"👤 Karta egasi: <b>{escape(main_bot.settings.card_holder)}</b>\n\n"
            f"To‘ldirmoqchi bo‘lgan summani so‘mda yuboring (kamida {MIN_TOPUP_UZS:,} so‘m)."
        )
        return
    await state.clear()
    await message.answer(
        "👋 <b>Tez Slayd’ga xush kelibsiz!</b>\n\n"
        "Taqdimot yaratish va buyurtmalarni boshqarish Mini App orqali amalga oshiriladi.\n\n"
        f"🌐 <a href=\"{MINIAPP_URL}\">Tez Slayd Mini App</a>"
    )


@router.message(TopupStates.waiting_amount, F.text)
async def receive_topup_amount(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").replace(" ", "").replace(",", "")
    if not raw.isdigit() or int(raw) < MIN_TOPUP_UZS:
        await message.answer(f"Summani raqam bilan kiriting. Eng kam miqdor {MIN_TOPUP_UZS:,} so‘m.")
        return
    amount = int(raw)
    await state.update_data(topup_amount=amount)
    await state.set_state(TopupStates.waiting_receipt)
    await message.answer(
        f"💰 Summa: <b>{amount:,} so‘m</b>\n\n"
        "To‘lovni amalga oshiring va chek rasmini shu chatga yuboring."
    )


@router.message(TopupStates.waiting_receipt, F.photo)
async def receive_topup_receipt(message: Message, state: FSMContext, bot) -> None:
    user = message.from_user
    if user is None or not message.photo:
        return
    data = await state.get_data()
    amount = int(data.get("topup_amount") or 0)
    if amount < MIN_TOPUP_UZS:
        await state.clear()
        await message.answer("To‘lov summasi topilmadi. Balans bo‘limidan qayta boshlang.")
        return
    receipt_id = message.photo[-1].file_id
    with _topup_connection() as conn:
        _ensure_topups_table(conn)
        cur = conn.execute(
            "INSERT INTO miniapp_topups (telegram_id, amount_uzs, receipt_file_id) VALUES (?, ?, ?)",
            (user.id, amount, receipt_id),
        )
        topup_id = int(cur.lastrowid)
    await state.clear()
    admins = _admin_ids()
    caption = (
        "💳 <b>Yangi balans to‘ldirish so‘rovi</b>\n\n"
        f"🆔 So‘rov: <code>#{topup_id}</code>\n"
        f"👤 Foydalanuvchi: <code>{user.id}</code>\n"
        f"💰 Summa: <b>{amount:,} so‘m</b>\n"
        f"🔗 @{escape(user.username or 'username_yo‘q')}"
    )
    sent = 0
    for admin_id in admins:
        try:
            await bot.send_photo(
                chat_id=admin_id,
                photo=receipt_id,
                caption=caption,
                reply_markup=_review_keyboard(topup_id),
            )
            sent += 1
        except Exception:
            continue
    if sent:
        await message.answer("✅ Chek adminga yuborildi. Tasdiqlangach balansingiz to‘ldiriladi.")
    else:
        await message.answer("⚠️ Chek saqlandi, ammo adminga yetkazilmadi. Admin bilan bog‘laning.")


@router.message(TopupStates.waiting_receipt)
async def receipt_required(message: Message) -> None:
    await message.answer("Iltimos, to‘lov chekini rasm ko‘rinishida yuboring.")


@router.callback_query(F.data.startswith("topup:"))
async def review_topup(callback: CallbackQuery, bot) -> None:
    user = callback.from_user
    if user is None or not _is_admin(user.id):
        await callback.answer("Ruxsat yo‘q.", show_alert=True)
        return
    try:
        _, action, raw_id = (callback.data or "").split(":", 2)
        topup_id = int(raw_id)
    except (ValueError, TypeError):
        await callback.answer("So‘rov noto‘g‘ri.", show_alert=True)
        return
    if action not in {"approve", "reject"}:
        await callback.answer("Noma’lum amal.", show_alert=True)
        return

    with _topup_connection() as conn:
        _ensure_topups_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT telegram_id, amount_uzs, status FROM miniapp_topups WHERE id=?",
            (topup_id,),
        ).fetchone()
        if not row or row["status"] != "pending":
            await callback.answer("Bu so‘rov allaqachon ko‘rib chiqilgan.", show_alert=True)
            return
        new_status = "approved" if action == "approve" else "rejected"
        conn.execute(
            """UPDATE miniapp_topups SET status=?, reviewed_by=?, reviewed_at=?
               WHERE id=? AND status='pending'""",
            (new_status, user.id, datetime.now(timezone.utc).isoformat(timespec="seconds"), topup_id),
        )
        if action == "approve":
            conn.execute(
                "UPDATE users SET balance_uzs=COALESCE(balance_uzs,0)+? WHERE telegram_id=?",
                (int(row["amount_uzs"]), int(row["telegram_id"])),
            )

    if action == "approve":
        await bot.send_message(
            int(row["telegram_id"]),
            f"✅ Balansingiz {int(row['amount_uzs']):,} so‘mga to‘ldirildi."
        )
        result_text = "Tasdiqlandi"
    else:
        await bot.send_message(
            int(row["telegram_id"]),
            "❌ Balans to‘ldirish so‘rovingiz rad etildi. Batafsil ma’lumot uchun admin bilan bog‘laning."
        )
        result_text = "Rad etildi"
    if callback.message:
        try:
            await callback.message.edit_caption(
                caption=(callback.message.caption or "") + f"\n\n<b>{result_text}</b> • Admin: <code>{user.id}</code>",
                reply_markup=None,
            )
        except Exception:
            pass
    await callback.answer(result_text)


@router.message(lambda message: message.text and message.text.strip().lower() in {"/help", "yordam"})
async def help_miniapp(message: Message) -> None:
    await message.answer(
        "<b>Tez Slayd yordam</b>\n\n"
        "Taqdimot yaratish, balans va buyurtmalar holati Mini App ichida.\n"
        "Balansni to‘ldirish uchun Mini App’dagi Balans bo‘limidan foydalaning.\n"
        f"🌐 <a href=\"{MINIAPP_URL}\">Tez Slayd Mini App</a>"
    )
