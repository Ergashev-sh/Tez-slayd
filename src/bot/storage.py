"""Restart-safe FSM storage backed by the project's own SQLite database.

aiogram only ships ``MemoryStorage`` (lost on every restart/redeploy) and a
Redis-backed storage (an extra service this project does not run). Since the
webhook runtime already owns a SQLite database with WAL mode and busy
timeouts (see ``main_bot._db_connection``), this module persists FSM state
and data there instead, so an in-progress conversation (for example: a user
mid-way through sending a top-up receipt) survives a worker restart or
redeploy instead of silently resetting to "no state".

The table is intentionally tiny and self-contained: it has no foreign keys
into business tables, so it can be created defensively from any entrypoint
without depending on initialization order.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
from contextlib import AbstractContextManager, contextmanager
from typing import Any, Callable, Iterator, Mapping

from aiogram.fsm.storage.base import BaseStorage, StorageKey

ConnectionFactory = Callable[[], AbstractContextManager[sqlite3.Connection]]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS fsm_storage (
    storage_key TEXT PRIMARY KEY,
    state       TEXT,
    data_json   TEXT NOT NULL DEFAULT '{}',
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
)
"""


def ensure_fsm_schema(conn: sqlite3.Connection) -> None:
    """Create the FSM table if it does not exist yet. Safe to call repeatedly."""
    conn.execute(_SCHEMA)


def _storage_key(key: StorageKey) -> str:
    # destiny already defaults to "default"; thread_id / business_connection_id
    # are optional and included so topic- or business-chat-scoped state never
    # collides with the plain chat's state.
    return ":".join(
        str(part) for part in (
            key.bot_id, key.chat_id, key.user_id, key.thread_id,
            key.business_connection_id, key.destiny,
        )
    )


class SQLiteStorage(BaseStorage):
    """FSM storage that persists state/data as rows in the project SQLite DB.

    All I/O happens on a worker thread via ``asyncio.to_thread`` so the event
    loop driving the webhook runtime is never blocked on disk access, mirroring
    how the rest of the codebase (``main_bot.upsert_user`` and friends) already
    bridges sync SQLite calls into async handlers.
    """

    def __init__(self, connection_factory: ConnectionFactory):
        self._connection_factory = connection_factory

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with self._connection_factory() as conn:
            ensure_fsm_schema(conn)
            yield conn

    # -- sync helpers run inside asyncio.to_thread -------------------------
    def _sync_set_state(self, key: StorageKey, state: str | None) -> None:
        storage_key = _storage_key(key)
        with self._connect() as conn:
            if state is None:
                existing = conn.execute(
                    "SELECT data_json FROM fsm_storage WHERE storage_key=?", (storage_key,)
                ).fetchone()
                if existing is None or existing[0] in (None, "{}"):
                    conn.execute("DELETE FROM fsm_storage WHERE storage_key=?", (storage_key,))
                    return
            conn.execute(
                """INSERT INTO fsm_storage(storage_key, state, updated_at)
                   VALUES (?, ?, datetime('now'))
                   ON CONFLICT(storage_key) DO UPDATE SET
                       state=excluded.state, updated_at=excluded.updated_at""",
                (storage_key, state),
            )

    def _sync_get_state(self, key: StorageKey) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT state FROM fsm_storage WHERE storage_key=?", (_storage_key(key),)
            ).fetchone()
            return row[0] if row else None

    def _sync_set_data(self, key: StorageKey, data: Mapping[str, Any]) -> None:
        storage_key = _storage_key(key)
        payload = json.dumps(dict(data), ensure_ascii=False)
        with self._connect() as conn:
            if not data:
                existing = conn.execute(
                    "SELECT state FROM fsm_storage WHERE storage_key=?", (storage_key,)
                ).fetchone()
                if existing is None or existing[0] is None:
                    conn.execute("DELETE FROM fsm_storage WHERE storage_key=?", (storage_key,))
                    return
            conn.execute(
                """INSERT INTO fsm_storage(storage_key, data_json, updated_at)
                   VALUES (?, ?, datetime('now'))
                   ON CONFLICT(storage_key) DO UPDATE SET
                       data_json=excluded.data_json, updated_at=excluded.updated_at""",
                (storage_key, payload),
            )

    def _sync_get_data(self, key: StorageKey) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT data_json FROM fsm_storage WHERE storage_key=?", (_storage_key(key),)
            ).fetchone()
            if not row or not row[0]:
                return {}
            try:
                return json.loads(row[0])
            except json.JSONDecodeError:
                return {}

    # -- BaseStorage interface ---------------------------------------------
    async def set_state(self, key: StorageKey, state: Any = None) -> None:
        value = state.state if hasattr(state, "state") else state
        await asyncio.to_thread(self._sync_set_state, key, value)

    async def get_state(self, key: StorageKey) -> str | None:
        return await asyncio.to_thread(self._sync_get_state, key)

    async def set_data(self, key: StorageKey, data: Mapping[str, Any]) -> None:
        await asyncio.to_thread(self._sync_set_data, key, data)

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        return await asyncio.to_thread(self._sync_get_data, key)

    async def close(self) -> None:
        # Connections are opened/closed per call via the connection factory;
        # nothing persistent to release here.
        return None
