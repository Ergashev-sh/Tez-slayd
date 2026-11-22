"""Application configuration."""

import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Required environment variable is missing: {name}")
    return value


class Settings:
    BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
    ADMIN_ID = os.getenv("ADMIN_ID", "").strip()
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    APP_ENV = os.getenv("APP_ENV", "development").strip()
    APP_SECRET_KEY = os.getenv("APP_SECRET_KEY", "change-this-before-deployment")
    DATABASE_PATH = os.getenv("DATABASE_PATH", "data/tez_slayd.sqlite3")
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()


settings = Settings()
