"""Telegram bot message handlers."""

from src.bot.handlers.presentation import router as presentation_router
from src.bot.handlers.start import router as basic_router
from src.bot.handlers.wallet import router as wallet_router

__all__ = ["basic_router", "presentation_router", "wallet_router"]
