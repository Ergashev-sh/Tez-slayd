"""Telegram-based archive helpers for Tez Slayd.

Large presentation files stay in Telegram storage; SQLite keeps only small metadata
and Telegram file_id values.
"""
import sqlite3
from typing import Any


def init_storage_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            telegram_id INTEGER PRIMARY KEY,
            username TEXT,
            full_name TEXT,
            first_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            last_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            presentations_count INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS app_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS storage_topics (
            topic_key TEXT PRIMARY KEY,
            topic_name TEXT NOT NULL,
            message_thread_id INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS presentation_templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            telegram_file_id TEXT NOT NULL,
            original_file_name TEXT NOT NULL,
            mime_type TEXT,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS archived_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER NOT NULL,
            request_id INTEGER,
            file_type TEXT NOT NULL,
            telegram_file_id TEXT NOT NULL,
            caption TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    columns = {row[1] for row in conn.execute("PRAGMA table_info(presentation_templates)")}
    if "preview_file_id" not in columns:
        conn.execute("ALTER TABLE presentation_templates ADD COLUMN preview_file_id TEXT")


def register_user(conn: sqlite3.Connection, user: Any) -> None:
    full_name = " ".join(part for part in [user.first_name, user.last_name] if part)
    conn.execute(
        """
        INSERT INTO users (telegram_id, username, full_name)
        VALUES (?, ?, ?)
        ON CONFLICT(telegram_id) DO UPDATE SET
            username = excluded.username,
            full_name = excluded.full_name,
            last_seen_at = CURRENT_TIMESTAMP
        """,
        (user.id, user.username, full_name),
    )


def set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO app_settings(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def get_setting(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_topic(conn: sqlite3.Connection, key: str, name: str, thread_id: int) -> None:
    conn.execute(
        """
        INSERT INTO storage_topics(topic_key, topic_name, message_thread_id)
        VALUES (?, ?, ?)
        ON CONFLICT(topic_key) DO UPDATE SET
            topic_name = excluded.topic_name,
            message_thread_id = excluded.message_thread_id
        """,
        (key, name, thread_id),
    )


def get_topic(conn: sqlite3.Connection, key: str) -> int | None:
    row = conn.execute(
        "SELECT message_thread_id FROM storage_topics WHERE topic_key = ?", (key,)
    ).fetchone()
    return int(row["message_thread_id"]) if row else None


def save_archived_file(
    conn: sqlite3.Connection,
    telegram_id: int,
    request_id: int | None,
    file_type: str,
    telegram_file_id: str,
    caption: str | None,
) -> None:
    conn.execute(
        """
        INSERT INTO archived_files
        (telegram_id, request_id, file_type, telegram_file_id, caption)
        VALUES (?, ?, ?, ?, ?)
        """,
        (telegram_id, request_id, file_type, telegram_file_id, caption),
    )
