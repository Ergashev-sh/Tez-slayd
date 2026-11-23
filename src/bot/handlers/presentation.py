"""Taqdimot yaratish oqimi — FSM asosida."""

from __future__ import annotations

import asyncio
import logging
from html import escape
from io import BytesIO

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from src.generator import build_presentation, generate_outline

logger = logging.getLogger("tez-slayd.handlers.presentation")
router = Router(name="presentation")

# ---------------------------------------------------------------------------
# FSM holatlari
# ---------------------------------------------------------------------------

class OrderStates(StatesGroup):
    waiting_topic = State()
    waiting_slide_count = State()
    confirming = State()


# ---------------------------------------------------------------------------
# Slayd soni variantlari
# ---------------------------------------------------------------------------

SLIDE_OPTIONS = [8, 10, 12, 15, 20]


def _slide_count_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=f"{n} ta slayd", callback_data=f"slides:{n}")
        for n in SLIDE_OPTIONS
    ]
    rows = [buttons[i:i+3] for i in range(0, len(buttons), 3)]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Ha, yaratish", callback_data="confirm:yes"),
            InlineKeyboardButton(text="❌ Bekor qilish", callback_data="confirm:no"),
        ]
    ])


# ---------------------------------------------------------------------------
# Handlerlar
# ---------------------------------------------------------------------------

@router.message(Command("create"))
async def cmd_create(message: Message, state: FSMContext) -> None:
    """Foydalanuvchi /create yozganda oqimni boshlaydi."""
    await state.set_state(OrderStates.waiting_topic)
    await message.answer(
        "🎓 <b>Taqdimot yaratish</b>\n\n"
        "Taqdimot mavzusini yozing:\n"
        "<i>Masalan: Sun'iy intellekt va uning kelajagi</i>",
    )


@router.message(OrderStates.waiting_topic)
async def got_topic(message: Message, state: FSMContext) -> None:
    topic = (message.text or "").strip()
    if len(topic) < 3:
        await message.answer("⚠️ Mavzu juda qisqa. Iltimos, to'liqroq yozing.")
        return
    if len(topic) > 200:
        await message.answer("⚠️ Mavzu juda uzun (200 belgidan oshmasin).")
        return

    await state.update_data(topic=topic)
    await state.set_state(OrderStates.waiting_slide_count)
    await message.answer(
        f"📋 Mavzu: <b>{escape(topic)}</b>\n\n"
        "Nechta slayd bo'lsin?",
        reply_markup=_slide_count_keyboard(),
    )


@router.callback_query(OrderStates.waiting_slide_count, F.data.startswith("slides:"))
async def got_slide_count(callback: CallbackQuery, state: FSMContext) -> None:
    if not callback.data:
        await callback.answer("Noto'g'ri so'rov.")
        return
    slide_count = int(callback.data.split(":")[1])
    data = await state.get_data()
    topic = data["topic"]

    await state.update_data(slide_count=slide_count)
    await state.set_state(OrderStates.confirming)

    await callback.message.edit_text(  # type: ignore[union-attr]
        f"📋 <b>Buyurtma tafsilotlari</b>\n\n"
        f"Mavzu: <b>{escape(topic)}</b>\n"
        f"Slaydlar soni: <b>{slide_count} ta</b>\n\n"
        "Tasdiqlansinmi?",
        reply_markup=_confirm_keyboard(),
    )
    await callback.answer()


@router.callback_query(OrderStates.confirming, F.data == "confirm:no")
async def confirm_no(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(  # type: ignore[union-attr]
        "❌ Bekor qilindi. Qaytadan boshlash uchun /create yozing."
    )
    await callback.answer()


@router.callback_query(OrderStates.confirming, F.data == "confirm:yes")
async def confirm_yes(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    topic: str = data["topic"]
    slide_count: int = data["slide_count"]
    await state.clear()

    await callback.message.edit_text(  # type: ignore[union-attr]
        f"⏳ <b>{escape(topic)}</b> mavzusida {slide_count} ta slaydli "
        "taqdimot tayyorlanmoqda...\n\n"
        "Bu 15–30 soniya olishi mumkin."
    )
    await callback.answer()

    user_id = callback.from_user.id if callback.from_user else 0
    logger.info("Taqdimot yaratish boshlandi: user=%d mavzu=%r slayd=%d", user_id, topic, slide_count)

    try:
        outline = await generate_outline(topic, slide_count)
        # build_presentation CPU-bound — thread pool da ishlatamiz
        loop = asyncio.get_event_loop()
        pptx_buf: BytesIO = await loop.run_in_executor(None, build_presentation, outline)
    except RuntimeError as exc:
        # Gemini API muammolari (timeout, quota, server xatosi)
        logger.exception("Taqdimot yaratishda xato: user=%d", user_id)
        await callback.message.answer(  # type: ignore[union-attr]
            "⚠️ <b>Vaqtinchalik texnik nosozlik.</b>\n\n"
            "AI serveri hozir band yoki sekin ishlayapti. "
            "Iltimos, 1–2 daqiqadan so'ng qayta urining.\n\n"
            f"<i>{escape(str(exc)[:200])}</i>"
        )
        return
    except ValueError as exc:
        # Parse yoki validatsiya xatolari
        logger.exception("Taqdimot yaratishda xato: user=%d", user_id)
        await callback.message.answer(  # type: ignore[union-attr]
            "⚠️ <b>Mavzu bilan bog'liq muammo.</b>\n\n"
            f"{escape(str(exc)[:200])}\n\n"
            "Mavzuni boshqacha yozib qayta urining."
        )
        return
    except Exception as exc:
        logger.exception("Taqdimot yaratishda kutilmagan xato: user=%d", user_id)
        await callback.message.answer(  # type: ignore[union-attr]
            "⚠️ <b>Kutilmagan xatolik yuz berdi.</b>\n\n"
            "Iltimos, keyinroq qayta urining."
        )
        return

    safe_name = "".join(c if c.isalnum() or c in " _-" else "_" for c in topic)[:60]
    filename = f"{safe_name}.pptx"

    await callback.message.answer_document(  # type: ignore[union-attr]
        document=BufferedInputFile(pptx_buf.read(), filename=filename),
        caption=(
            f"✅ <b>{escape(topic)}</b>\n"
            f"📊 {len(outline.slides)} ta slayd tayyor!\n\n"
            "Faylni Microsoft PowerPoint yoki Google Slides da ochishingiz mumkin."
        ),
    )
    logger.info("Taqdimot yuborildi: user=%d fayl=%s", user_id, filename)
