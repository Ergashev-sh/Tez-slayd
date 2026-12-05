"""SQLite-backed FSM storage must survive being recreated (simulated restart)."""
import asyncio
import sqlite3
import tempfile
import unittest
from contextlib import closing, contextmanager
from pathlib import Path

from aiogram.fsm.storage.base import StorageKey

from src.bot.storage import SQLiteStorage, ensure_fsm_schema


def _run(coro):
    return asyncio.run(coro)


class SQLiteFSMStorageTests(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "fsm-test.sqlite3"

        @contextmanager
        def factory():
            # Mirrors main_bot._db_connection: a fresh connection per call so
            # it is safe to use from whichever thread asyncio.to_thread picks.
            conn = sqlite3.connect(self.db_path, timeout=15)
            conn.row_factory = sqlite3.Row
            try:
                with conn:
                    yield conn
            finally:
                conn.close()

        self.factory = factory
        self.key = StorageKey(bot_id=1, chat_id=100, user_id=200)

    def tearDown(self):
        self._tmpdir.cleanup()

    def _row_count(self) -> int:
        with closing(sqlite3.connect(self.db_path)) as conn:
            with conn:
                ensure_fsm_schema(conn)
                return conn.execute("SELECT COUNT(*) FROM fsm_storage").fetchone()[0]

    def test_state_and_data_round_trip(self):
        storage = SQLiteStorage(self.factory)
        _run(storage.set_state(self.key, "waiting_receipt"))
        _run(storage.set_data(self.key, {"payment_id": "abc123"}))

        self.assertEqual(_run(storage.get_state(self.key)), "waiting_receipt")
        self.assertEqual(_run(storage.get_data(self.key)), {"payment_id": "abc123"})

    def test_state_survives_new_storage_instance(self):
        """A new SQLiteStorage (as created on worker restart) must see prior state."""
        first = SQLiteStorage(self.factory)
        _run(first.set_state(self.key, "waiting_receipt"))
        _run(first.set_data(self.key, {"payment_id": "abc123"}))

        second = SQLiteStorage(self.factory)
        self.assertEqual(_run(second.get_state(self.key)), "waiting_receipt")
        self.assertEqual(_run(second.get_data(self.key)), {"payment_id": "abc123"})

    def test_clearing_state_and_data_removes_the_row(self):
        storage = SQLiteStorage(self.factory)
        _run(storage.set_state(self.key, "waiting_receipt"))
        _run(storage.set_data(self.key, {"payment_id": "abc123"}))

        _run(storage.set_state(self.key, None))
        _run(storage.set_data(self.key, {}))

        self.assertIsNone(_run(storage.get_state(self.key)))
        self.assertEqual(_run(storage.get_data(self.key)), {})
        self.assertEqual(self._row_count(), 0)

    def test_different_chats_do_not_share_state(self):
        storage = SQLiteStorage(self.factory)
        other_key = StorageKey(bot_id=1, chat_id=999, user_id=999)

        _run(storage.set_state(self.key, "waiting_receipt"))
        self.assertIsNone(_run(storage.get_state(other_key)))


if __name__ == "__main__":
    unittest.main()
