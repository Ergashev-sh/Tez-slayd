"""Tests for persistent FSM state and data."""
import asyncio
import tempfile
import unittest
import sqlite3
from pathlib import Path

from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.state import State, StatesGroup

from src.storage.fsm import SQLiteFSMStorage


class FormStates(StatesGroup):
    topic = State()


class SQLiteFSMStorageTests(unittest.TestCase):
    def test_connection_is_closed_after_success_and_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = SQLiteFSMStorage(Path(directory) / "bot.sqlite3")
            with storage._connection() as connection:
                connection.execute("SELECT 1")
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute("SELECT 1")

            with self.assertRaises(RuntimeError):
                with storage._connection() as failed_connection:
                    failed_connection.execute(
                        "INSERT INTO fsm_storage(storage_key, state) VALUES ('rollback', 'state')"
                    )
                    raise RuntimeError("rollback test")
            with self.assertRaises(sqlite3.ProgrammingError):
                failed_connection.execute("SELECT 1")
            with storage._connection() as check:
                row = check.execute(
                    "SELECT 1 FROM fsm_storage WHERE storage_key='rollback'"
                ).fetchone()
            self.assertIsNone(row)

    def test_state_and_data_survive_storage_recreation(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "bot.sqlite3"
            key = StorageKey(bot_id=100, chat_id=200, user_id=200)

            first = SQLiteFSMStorage(database)

            async def save():
                await first.set_state(key, FormStates.topic)
                await first.set_data(
                    key,
                    {"topic": "Sun’iy intellekt", "slide_count": 10},
                )
                await first.close()

            asyncio.run(save())

            # Simulate a process/worker restart by creating a new storage object.
            second = SQLiteFSMStorage(database)

            async def restore():
                state = await second.get_state(key)
                data = await second.get_data(key)
                await second.close()
                return state, data

            state, data = asyncio.run(restore())
            self.assertEqual(state, FormStates.topic.state)
            self.assertEqual(data["topic"], "Sun’iy intellekt")
            self.assertEqual(data["slide_count"], 10)

    def test_invalid_stored_json_returns_empty_dictionary(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = SQLiteFSMStorage(Path(directory) / "bot.sqlite3")
            key = StorageKey(bot_id=100, chat_id=1, user_id=1)
            storage_key = storage._key(key)
            with storage._connection() as connection:
                connection.execute(
                    "INSERT INTO fsm_storage(storage_key, data) VALUES (?, ?)",
                    (storage_key, "{invalid-json"),
                )

            self.assertEqual(asyncio.run(storage.get_data(key)), {})

    def test_set_data_rejects_non_dictionary_values(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = SQLiteFSMStorage(Path(directory) / "bot.sqlite3")
            key = StorageKey(bot_id=100, chat_id=1, user_id=1)

            async def run():
                with self.assertRaises(TypeError):
                    await storage.set_data(key, ["not", "a", "dictionary"])

            asyncio.run(run())

    def test_users_have_isolated_fsm_records(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = SQLiteFSMStorage(Path(directory) / "bot.sqlite3")
            first = StorageKey(bot_id=100, chat_id=1, user_id=1)
            second = StorageKey(bot_id=100, chat_id=2, user_id=2)

            async def run():
                await storage.set_state(first, "PresentationForm:topic")
                await storage.set_data(first, {"topic": "Birinchi"})
                return await storage.get_state(second), await storage.get_data(second)

            state, data = asyncio.run(run())
            self.assertIsNone(state)
            self.assertEqual(data, {})

    def test_clearing_state_keeps_data_until_data_is_cleared(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = SQLiteFSMStorage(Path(directory) / "bot.sqlite3")
            key = StorageKey(bot_id=100, chat_id=1, user_id=1)

            async def run():
                await storage.set_state(key, "PresentationForm:topic")
                await storage.set_data(key, {"topic": "Sinov"})
                await storage.set_state(key, None)
                return await storage.get_state(key), await storage.get_data(key)

            state, data = asyncio.run(run())
            self.assertIsNone(state)
            self.assertEqual(data, {"topic": "Sinov"})


if __name__ == "__main__":
    unittest.main()
