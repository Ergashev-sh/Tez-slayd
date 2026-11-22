"""Persistent aiogram FSM storage backed by the application's SQLite database.

State and form data survive WSGI worker restarts without adding Redis or another
external service. Each operation opens a short-lived SQLite connection so the
storage is safe to share between the webhook event-loop thread and request threads.
"""
from __future__ import annotations

import asyncio
import json
from contextlib import contextmanager
import sqlite3
from pathlib import Path
from typing import Any, Iterator

from aiogram.fsm.state import State
from aiogram.fsm.storage.base import BaseStorage, StorageKey


class SQLiteFSMStorage(BaseStorage):
    """A small SQLite implementation of aiogram's BaseStorage contract."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 15000")
        return connection

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """Commit or roll back one short-lived connection, then always close it."""
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS fsm_storage (
                    storage_key TEXT PRIMARY KEY,
                    state TEXT,
                    data TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    @staticmethod
    def _key(key: StorageKey) -> str:
        return json.dumps(
            {
                "bot_id": key.bot_id,
                "chat_id": key.chat_id,
                "user_id": key.user_id,
                "thread_id": key.thread_id,
                "business_connection_id": key.business_connection_id,
                "destiny": key.destiny,
            },
            sort_keys=True,
            separators=(",", ":"),
        )

    @staticmethod
    def _state_value(state: str | State | None) -> str | None:
        if state is None:
            return None
        if isinstance(state, State):
            return state.state
        return str(state)

    def _get_state(self, storage_key: str) -> str | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT state FROM fsm_storage WHERE storage_key = ?",
                (storage_key,),
            ).fetchone()
        return row["state"] if row else None

    async def set_state(
        self, key: StorageKey, state: str | State | None = None
    ) -> None:
        storage_key = self._key(key)
        state_value = self._state_value(state)
        await asyncio.to_thread(self._set_state, storage_key, state_value)

    def _set_state(self, storage_key: str, state: str | None) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO fsm_storage (storage_key, state)
                VALUES (?, ?)
                ON CONFLICT(storage_key) DO UPDATE SET
                    state = excluded.state,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (storage_key, state),
            )

    async def get_state(self, key: StorageKey) -> str | None:
        return await asyncio.to_thread(self._get_state, self._key(key))

    async def set_data(self, key: StorageKey, data: dict[str, Any]) -> None:
        if not isinstance(data, dict):
            raise TypeError("FSM data must be a dictionary.")
        storage_key = self._key(key)
        encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        await asyncio.to_thread(self._set_data, storage_key, encoded)

    def _set_data(self, storage_key: str, encoded: str) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO fsm_storage (storage_key, data)
                VALUES (?, ?)
                ON CONFLICT(storage_key) DO UPDATE SET
                    data = excluded.data,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (storage_key, encoded),
            )

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        encoded = await asyncio.to_thread(self._get_data, self._key(key))
        try:
            value = json.loads(encoded)
        except (TypeError, json.JSONDecodeError):
            return {}
        return value if isinstance(value, dict) else {}

    def _get_data(self, storage_key: str) -> str:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT data FROM fsm_storage WHERE storage_key = ?",
                (storage_key,),
            ).fetchone()
        return row["data"] if row else "{}"

    async def close(self) -> None:
        # Connections are scoped to individual operations; nothing stays open.
        return None
