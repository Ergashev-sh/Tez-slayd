"""Telegram-only presentation storage helpers."""
from __future__ import annotations

import json
import os
import sqlite3
from typing import Any

from aiogram.types import BufferedInputFile


def ensure_schema(conn: sqlite3.Connection) -> None:
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(miniapp_orders)")}
    for name, declaration in {
        "tg_file_id": "TEXT", "storage_msg_id": "INTEGER",
        "slides_json": "TEXT", "theme_id": "TEXT", "user_id": "INTEGER",
    }.items():
        if name not in columns:
            try:
                conn.execute(f"ALTER TABLE miniapp_orders ADD COLUMN {name} {declaration}")
            except sqlite3.OperationalError as exc:
                # Concurrent order requests can both observe the same missing
                # column; only one ALTER wins, and the other verifies that race.
                if "duplicate column name" not in str(exc).casefold():
                    raise
                refreshed = {row["name"] for row in conn.execute("PRAGMA table_info(miniapp_orders)")}
                if name not in refreshed:
                    raise
    conn.execute("CREATE INDEX IF NOT EXISTS idx_miniapp_orders_telegram_file ON miniapp_orders(telegram_id,status,id DESC)")


def storage_target(conn: sqlite3.Connection) -> tuple[int, int]:
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='app_settings'").fetchone()
    rows = {r["setting_key"]: r["setting_value"] for r in conn.execute(
        "SELECT setting_key,setting_value FROM app_settings WHERE setting_key IN "
        "('storage_channel_id','warehouse_chat_id','storage_presentations_thread_id','presentations_thread_id')"
    )} if exists else {}
    chat_raw = os.getenv("STORAGE_CHANNEL_ID", "").strip() or rows.get("storage_channel_id") or rows.get("warehouse_chat_id")
    thread_raw = os.getenv("STORAGE_PRESENTATIONS_THREAD_ID", "").strip() or rows.get("storage_presentations_thread_id") or rows.get("presentations_thread_id")
    if not chat_raw:
        raise RuntimeError("storage_channel_id_not_configured")
    if not thread_raw:
        raise RuntimeError("storage_presentations_thread_id_not_configured")
    try:
        chat_id, thread_id = int(chat_raw), int(thread_raw)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("storage_target_configuration_invalid") from exc
    if chat_id >= 0 or thread_id <= 0:
        raise RuntimeError("storage_target_must_be_private_forum_group_and_valid_topic")
    return chat_id, thread_id


def encode_slides(slides: list[dict[str, Any]]) -> str:
    if not isinstance(slides, list) or not slides:
        raise ValueError("slides_json_requires_nonempty_list")
    return json.dumps(slides, ensure_ascii=False, separators=(",", ":"), default=str)


def decode_slides(payload: str | None) -> list[dict[str, Any]]:
    if not payload:
        raise ValueError("slides_json_missing")
    value = json.loads(payload)
    if not isinstance(value, list) or not value or not all(isinstance(x, dict) for x in value):
        raise ValueError("slides_json_invalid")
    return value


async def deliver_by_file_id(bot, chat_id: int, file_id: str, caption: str):
    """Forward a Telegram-hosted document without downloading or re-uploading it."""
    if not file_id:
        raise ValueError("telegram_file_id_missing")
    return await bot.send_document(chat_id=chat_id, document=file_id, caption=caption, parse_mode="HTML")


async def archive_presentation(bot, chat_id: int, thread_id: int, pptx_bytes: bytes,
                               filename: str, caption: str) -> dict[str, int | str]:
    if not pptx_bytes:
        raise ValueError("pptx_bytes_empty")
    message = await bot.send_document(
        chat_id=chat_id, message_thread_id=thread_id,
        document=BufferedInputFile(pptx_bytes, filename=filename),
        caption=caption, parse_mode="HTML",
    )
    document = getattr(message, "document", None)
    file_id, message_id = getattr(document, "file_id", None), getattr(message, "message_id", None)
    if not file_id or not message_id:
        raise RuntimeError("telegram_archive_response_missing_document_ids")
    return {"file_id": str(file_id), "message_id": int(message_id)}
