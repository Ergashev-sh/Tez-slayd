"""Presentation project storage with SQLite fallback and PostgreSQL JSONB support."""
from __future__ import annotations

import json
import os
import sqlite3
from typing import Any


CREATE_SQLITE_PROJECTS = """
CREATE TABLE IF NOT EXISTS presentation_projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER,
    project_key TEXT NOT NULL UNIQUE,
    theme_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""


def ensure_projects_table(conn: sqlite3.Connection) -> None:
    conn.execute(CREATE_SQLITE_PROJECTS)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_presentation_projects_user "
        "ON presentation_projects(telegram_id, updated_at)"
    )


def save_project(
    conn: sqlite3.Connection,
    project_key: str,
    theme_id: str,
    payload: dict[str, Any],
    *,
    telegram_id: int | None = None,
) -> dict[str, Any]:
    ensure_projects_table(conn)
    conn.execute(
        """INSERT INTO presentation_projects
           (telegram_id,project_key,theme_id,payload)
           VALUES(?,?,?,?)
           ON CONFLICT(project_key) DO UPDATE SET
             telegram_id=excluded.telegram_id,
             theme_id=excluded.theme_id,
             payload=excluded.payload,
             updated_at=CURRENT_TIMESTAMP""",
        (
            telegram_id,
            project_key,
            theme_id,
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        ),
    )
    return load_project(conn, project_key)


def load_project(conn: sqlite3.Connection, project_key: str) -> dict[str, Any]:
    ensure_projects_table(conn)
    row = conn.execute(
        "SELECT project_key,theme_id,payload,telegram_id "
        "FROM presentation_projects WHERE project_key=?",
        (project_key,),
    ).fetchone()
    if row is None:
        return {}
    if hasattr(row, "keys"):
        return {
            "project_key": row["project_key"],
            "theme_id": row["theme_id"],
            "telegram_id": row["telegram_id"],
            "payload": json.loads(row["payload"]),
        }
    return {
        "project_key": row[0],
        "theme_id": row[1],
        "telegram_id": row[3],
        "payload": json.loads(row[2]),
    }


def postgres_project_jsonb_enabled() -> bool:
    return bool(os.getenv("DATABASE_URL", "").strip())


def save_project_postgres(
    project_key: str,
    theme_id: str,
    payload: dict[str, Any],
    *,
    telegram_id: int | None = None,
) -> dict[str, Any]:
    """Persist a presentation using PostgreSQL JSONB."""
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise RuntimeError("DATABASE_URL PostgreSQL ulanishi sozlanmagan.")
    from psycopg import connect
    from psycopg.types.json import Jsonb

    with connect(database_url) as conn:
        row = conn.execute(
            """INSERT INTO presentation_projects
               (telegram_id,project_key,theme_id,payload)
               VALUES(%s,%s,%s,%s)
               ON CONFLICT(project_key) DO UPDATE SET
                 telegram_id=EXCLUDED.telegram_id,
                 theme_id=EXCLUDED.theme_id,
                 payload=EXCLUDED.payload,
                 updated_at=NOW()
               RETURNING project_key,theme_id,telegram_id,payload""",
            (telegram_id, project_key, theme_id, Jsonb(payload)),
        ).fetchone()
    if row is None:
        raise RuntimeError("PostgreSQL loyihani qaytarmadi.")
    return {
        "project_key": row[0],
        "theme_id": row[1],
        "telegram_id": row[2],
        "payload": row[3],
    }


def load_project_postgres(project_key: str) -> dict[str, Any]:
    """Load one PostgreSQL JSONB-backed presentation."""
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise RuntimeError("DATABASE_URL PostgreSQL ulanishi sozlanmagan.")
    from psycopg import connect

    with connect(database_url) as conn:
        row = conn.execute(
            """SELECT project_key,theme_id,telegram_id,payload
               FROM presentation_projects WHERE project_key=%s""",
            (project_key,),
        ).fetchone()
    if row is None:
        return {}
    return {
        "project_key": row[0],
        "theme_id": row[1],
        "telegram_id": row[2],
        "payload": row[3],
    }
