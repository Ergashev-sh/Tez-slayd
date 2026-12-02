"""Tez Slayd Bot application entry point."""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from src.bot.handlers.presentation import router as presentation_router
from src.bot.handlers.start import router as basic_router
from src.bot.handlers.wallet import router as wallet_router
from src.config import settings
from src.database.db import init_db


def configure_logging() -> None:
    level = getattr(logging, settings.log_level, logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    logging.getLogger("aiogram").setLevel(level)


async def run_bot() -> None:
    settings.validate()
    init_db()

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher.include_router(basic_router)
    dispatcher.include_router(wallet_router)
    dispatcher.include_router(presentation_router)

    try:
        bot_info = await bot.get_me()
        logging.getLogger(__name__).info(
            "Bot authenticated successfully as @%s (id=%s)",
            bot_info.username,
            bot_info.id,
        )
        await dispatcher.start_polling(
            bot,
            allowed_updates=dispatcher.resolve_used_update_types(),
        )
    finally:
        await bot.session.close()
        logging.getLogger(__name__).info("Bot sessiyasi yopildi.")


def main() -> None:
    configure_logging()
    try:
        asyncio.run(run_bot())
    except KeyboardInterrupt:
        logging.getLogger(__name__).info("Bot stopped by keyboard interrupt.")


if __name__ == "__main__":
    main()
