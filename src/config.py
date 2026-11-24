"""Application configuration loaded from the project-root .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
_DEPRECATED_GEMINI_MODELS = {"gemini-2.5-flash", "models/gemini-2.5-flash"}


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _gemini_model() -> str:
    configured = _env("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    if configured in _DEPRECATED_GEMINI_MODELS:
        return DEFAULT_GEMINI_MODEL
    return configured or DEFAULT_GEMINI_MODEL


@dataclass(frozen=True, slots=True)
class Settings:
    bot_token: str = _env("BOT_TOKEN")
    admin_id: int | None = int(_env("ADMIN_ID")) if _env("ADMIN_ID").isdigit() else None
    gemini_api_key: str = _env("GEMINI_API_KEY")
    gemini_model: str = _gemini_model()
    app_env: str = _env("APP_ENV", "production")
    app_secret_key: str = _env("APP_SECRET_KEY")
    mini_app_url: str = _env("MINI_APP_URL", "https://tez-slayd-bot.alwaysdata.net/miniapp")
    public_base_url: str = _env("PUBLIC_BASE_URL", "https://tez-slayd-bot.alwaysdata.net")
    database_path: Path = Path(_env("DATABASE_PATH", "data/tez_slayd.sqlite3"))
    log_level: str = _env("LOG_LEVEL", "INFO").upper()

    # Click Shop API credentials. Values must be supplied by the merchant account.
    click_service_id: str = _env("CLICK_SERVICE_ID")
    click_merchant_id: str = _env("CLICK_MERCHANT_ID")
    click_secret_key: str = _env("CLICK_SECRET_KEY")

    # Telegram OIDC credentials are issued by @BotFather → Login Widget.
    telegram_login_client_id: str = _env("TELEGRAM_LOGIN_CLIENT_ID")
    telegram_login_client_secret: str = _env("TELEGRAM_LOGIN_CLIENT_SECRET")

    def resolved_database_path(self) -> Path:
        path = self.database_path
        return path if path.is_absolute() else ROOT_DIR / path

    def validate(self) -> None:
        if not self.bot_token:
            raise RuntimeError("BOT_TOKEN .env faylida sozlanmagan.")
        if not self.mini_app_url.startswith("https://"):
            raise RuntimeError("MINI_APP_URL HTTPS manzil bo‘lishi kerak.")
        if not self.public_base_url.startswith("https://"):
            raise RuntimeError("PUBLIC_BASE_URL HTTPS manzil bo‘lishi kerak.")
        if self.log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise RuntimeError("LOG_LEVEL noto‘g‘ri. DEBUG/INFO/WARNING/ERROR/CRITICAL dan foydalaning.")


settings = Settings()
