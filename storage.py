"""SQLite helpers. Templates are stored as BLOBs; generated PPTX files live in Telegram archive."""
import sqlite3
from typing import Any


def init_storage_schema(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        telegram_id INTEGER PRIMARY KEY, username TEXT, full_name TEXT,
        first_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        last_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        presentations_count INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS storage_topics (
        topic_key TEXT PRIMARY KEY, topic_name TEXT NOT NULL, message_thread_id INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS presentation_templates (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, description TEXT,
        telegram_file_id TEXT, original_file_name TEXT NOT NULL, mime_type TEXT,
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS archived_files (
        id INTEGER PRIMARY KEY AUTOINCREMENT, telegram_id INTEGER NOT NULL,
        request_id INTEGER, file_type TEXT NOT NULL, telegram_file_id TEXT NOT NULL,
        caption TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # The current application database may have been initialized by
    # src.database.db with first_name/last_name/created_at instead of the
    # legacy storage.py users schema. Migrate additively: never rebuild or
    # delete the users table, and preserve every existing user row.
    user_columns = {row[1] for row in conn.execute("PRAGMA table_info(users)")}
    user_migrations = {
        "full_name": "TEXT",
        "first_seen_at": "TEXT",
        "presentations_count": "INTEGER NOT NULL DEFAULT 0",
    }
    for name, sql_type in user_migrations.items():
        if name not in user_columns:
            conn.execute(f"ALTER TABLE users ADD COLUMN {name} {sql_type}")
            user_columns.add(name)

    if {"first_name", "last_name"}.issubset(user_columns):
        conn.execute("""
            UPDATE users
            SET full_name = TRIM(
                COALESCE(first_name, '') || ' ' || COALESCE(last_name, '')
            )
            WHERE full_name IS NULL OR full_name = ''
        """)

    if "created_at" in user_columns:
        conn.execute("""
            UPDATE users
            SET first_seen_at = COALESCE(NULLIF(created_at, ''), CURRENT_TIMESTAMP)
            WHERE first_seen_at IS NULL OR first_seen_at = ''
        """)
    else:
        conn.execute("""
            UPDATE users
            SET first_seen_at = CURRENT_TIMESTAMP
            WHERE first_seen_at IS NULL OR first_seen_at = ''
        """)

    columns = {row[1] for row in conn.execute("PRAGMA table_info(presentation_templates)")}
    migrations = {
        "preview_file_id": "TEXT",
        "file_data": "BLOB",
        "sha256": "TEXT",
        "slide_count": "INTEGER",
        "analysis_json": "TEXT",
    }
    for name, sql_type in migrations.items():
        if name not in columns:
            conn.execute(f"ALTER TABLE presentation_templates ADD COLUMN {name} {sql_type}")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS template_upload_jobs (
            file_unique_id TEXT PRIMARY KEY,
            telegram_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'processing',
            template_id INTEGER,
            error_message TEXT,
            stage TEXT,
            progress INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    upload_columns = {row[1] for row in conn.execute("PRAGMA table_info(template_upload_jobs)")}
    if "stage" not in upload_columns:
        conn.execute("ALTER TABLE template_upload_jobs ADD COLUMN stage TEXT")
    if "progress" not in upload_columns:
        conn.execute("ALTER TABLE template_upload_jobs ADD COLUMN progress INTEGER NOT NULL DEFAULT 0")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_template_upload_jobs_status ON template_upload_jobs(status, updated_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_archived_user_type ON archived_files(telegram_id, file_type, id DESC)")


def register_user(conn: sqlite3.Connection, user: Any) -> None:
    """Upsert a Telegram user across both legacy and current users-table schemas."""
    full_name = " ".join(part for part in [user.first_name, user.last_name] if part)
    available = {row[1] for row in conn.execute("PRAGMA table_info(users)")}

    insert_columns = ["telegram_id", "username"]
    insert_values = ["?", "?"]
    params: list[Any] = [user.id, user.username]
    update_columns = ["username=excluded.username"]

    for column, value in (
        ("first_name", user.first_name or ""),
        ("last_name", user.last_name or ""),
        ("full_name", full_name),
    ):
        if column in available:
            insert_columns.append(column)
            insert_values.append("?")
            params.append(value)
            update_columns.append(f"{column}=excluded.{column}")

    # The newer schema requires created_at and does not give it a default.
    # Include timestamp columns when present; only last_seen_at is refreshed
    # on conflict, so a user's original registration time remains unchanged.
    for column in ("created_at", "first_seen_at", "last_seen_at"):
        if column in available:
            insert_columns.append(column)
            insert_values.append("CURRENT_TIMESTAMP")
            if column == "last_seen_at":
                update_columns.append("last_seen_at=CURRENT_TIMESTAMP")

    sql = (
        f"INSERT INTO users ({', '.join(insert_columns)}) "
        f"VALUES ({', '.join(insert_values)}) "
        f"ON CONFLICT(telegram_id) DO UPDATE SET {', '.join(update_columns)}"
    )
    conn.execute(sql, params)


def set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute("INSERT INTO app_settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def get_setting(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM app_settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else None


def set_topic(conn: sqlite3.Connection, key: str, name: str, thread_id: int) -> None:
    conn.execute("""
        INSERT INTO storage_topics(topic_key,topic_name,message_thread_id) VALUES (?,?,?)
        ON CONFLICT(topic_key) DO UPDATE SET topic_name=excluded.topic_name,
        message_thread_id=excluded.message_thread_id
    """, (key, name, thread_id))


def get_topic(conn: sqlite3.Connection, key: str) -> int | None:
    row = conn.execute("SELECT message_thread_id FROM storage_topics WHERE topic_key=?", (key,)).fetchone()
    return int(row["message_thread_id"]) if row else None


def get_archived_presentation(conn: sqlite3.Connection, request_id: int):
    """Find the canonical archived PPTX for an order, if it was already stored."""
    return conn.execute(
        "SELECT id, telegram_file_id FROM archived_files "
        "WHERE request_id=? AND file_type='presentation' ORDER BY id LIMIT 1",
        (request_id,),
    ).fetchone()


def save_archived_file(conn: sqlite3.Connection, telegram_id: int, request_id: int | None,
                       file_type: str, telegram_file_id: str, caption: str | None) -> tuple[str, bool]:
    """Persist one canonical archive row per presentation request."""
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    if request_id is not None and file_type == "presentation":
        existing = get_archived_presentation(conn, request_id)
        if existing:
            return str(existing["telegram_file_id"]), False
    conn.execute("""
        INSERT INTO archived_files(telegram_id,request_id,file_type,telegram_file_id,caption)
        VALUES (?,?,?,?,?)
    """, (telegram_id, request_id, file_type, telegram_file_id, caption))
    return telegram_file_id, True
