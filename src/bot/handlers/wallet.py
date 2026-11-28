"""User wallet and transaction history handlers."""

from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from src.database.db import (
    get_balance,
    get_balance_transactions,
    upsert_user,
)

router = Router(name="wallet")


def _money(amount: int) -> str:
    return f"{amount:,}".replace(",", " ") + " so'm"


def _wallet_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📜 Tranzaksiyalar tarixi", callback_data="wallet:history")]
        ]
    )


def _history_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💰 Balansim", callback_data="wallet:balance")]
        ]
    )


def _register_user(message: Message) -> int | None:
    user = message.from_user
    if user is None:
        return None
    upsert_user(
        telegram_id=user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
    )
    return user.id


async def _send_balance(message: Message, telegram_id: int) -> None:
    balance = get_balance(telegram_id)
    await message.answer(
        "💰 <b>Hamyonim</b>\n\n"
        f"Joriy balans: <b>{_money(balance)}</b>\n\n"
        "Balansdagi barcha o'zgarishlarni tranzaksiyalar tarixidan ko'rishingiz mumkin.",
        reply_markup=_wallet_keyboard(),
    )


async def _send_history(message: Message, telegram_id: int) -> None:
    transactions = get_balance_transactions(telegram_id, limit=20)
    if not transactions:
        text = (
            "📜 <b>Tranzaksiyalar tarixi</b>\n\n"
            "Hozircha balans bo'yicha operatsiyalar mavjud emas."
        )
    else:
        lines = ["📜 <b>Tranzaksiyalar tarixi</b>", ""]
        for item in transactions:
            amount = int(item["amount_uzs"])
            sign = "+" if amount > 0 else "−"
            operation_names = {
                "topup": "Balans to'ldirildi",
                "admin_adjustment": "Admin operatsiyasi",
                "purchase": "Xarid",
                "refund": "Qaytarim",
            }
            operation = operation_names.get(item["operation"], "Balans operatsiyasi")
            description = escape(item["description"] or operation)
            created_at = escape(str(item["created_at"])[:16].replace("T", " "))
            lines.append(
                f"{'🟢' if amount > 0 else '🔴'} <b>{sign}{_money(abs(amount))}</b>\n"
                f"   {description}\n"
                f"   <i>{created_at} UTC</i>"
            )
        lines.extend(["", f"Joriy balans: <b>{_money(get_balance(telegram_id))}</b>"])
        text = "\n\n".join(lines)

    await message.answer(text, reply_markup=_history_keyboard())


@router.message(Command("balance", "wallet"))
async def balance_command(message: Message) -> None:
    telegram_id = _register_user(message)
    if telegram_id is None:
        await message.answer("Foydalanuvchi ma'lumotini aniqlab bo'lmadi.")
        return
    await _send_balance(message, telegram_id)


@router.message(Command("transactions", "history"))
async def transactions_command(message: Message) -> None:
    telegram_id = _register_user(message)
    if telegram_id is None:
        await message.answer("Foydalanuvchi ma'lumotini aniqlab bo'lmadi.")
        return
    await _send_history(message, telegram_id)


@router.callback_query(F.data == "wallet:history")
async def wallet_history_callback(callback: CallbackQuery) -> None:
    user = callback.from_user
    if user is None or callback.message is None:
        await callback.answer("So'rovni bajarib bo'lmadi.", show_alert=True)
        return
    upsert_user(
        telegram_id=user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
    )
    await callback.message.answer(
        "📜 Tranzaksiyalar tarixini ko'rish uchun /transactions buyrug'ini yuboring."
    )
    await callback.answer()


@router.callback_query(F.data == "wallet:balance")
async def wallet_balance_callback(callback: CallbackQuery) -> None:
    user = callback.from_user
    if user is None or callback.message is None:
        await callback.answer("So'rovni bajarib bo'lmadi.", show_alert=True)
        return
    upsert_user(
        telegram_id=user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
    )
    await callback.message.answer(
        "💰 Joriy balans: <b>" + _money(get_balance(user.id)) + "</b>"
    )
    await callback.answer()
