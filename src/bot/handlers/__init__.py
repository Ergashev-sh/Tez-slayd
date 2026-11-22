"""Telegram bot message handlers."""

from src.bot.handlers.presentation import router as presentation_router
from src.bot.handlers.start import router as basic_router

__all__ = ["basic_router", "presentation_router"]
