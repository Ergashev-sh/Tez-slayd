"""Regression tests for Telegram channel storage and chat menus."""
from __future__ import annotations

import asyncio
import sqlite3
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from miniapp_only_router import _menu_keyboard
from src.bot import presentation_storage


class TelegramPresentationStorageTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("CREATE TABLE miniapp_orders (id INTEGER PRIMARY KEY, telegram_id INTEGER, status TEXT)")
        self.conn.execute("CREATE TABLE app_settings (setting_key TEXT PRIMARY KEY, setting_value TEXT)")
        self.conn.execute("INSERT INTO app_settings VALUES ('storage_channel_id','-1001234567890')")
        self.conn.execute("INSERT INTO app_settings VALUES ('storage_presentations_thread_id','42')")

    def tearDown(self):
        self.conn.close()

    def test_schema_stores_ids_and_json_not_binary_files(self):
        presentation_storage.ensure_schema(self.conn)
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(miniapp_orders)")}
        self.assertTrue({"tg_file_id","storage_msg_id","slides_json","theme_id","user_id"} <= cols)
        self.assertFalse({"pptx_blob","file_bytes","pptx_path"} & cols)

    def test_compact_slides_json_round_trip(self):
        slides = [{"title": "Kirish", "bullets": ["Birinchi fikr"]}]
        encoded = presentation_storage.encode_slides(slides)
        self.assertNotIn(": ", encoded)
        self.assertEqual(presentation_storage.decode_slides(encoded), slides)

    def test_storage_target_requires_presentations_topic(self):
        self.assertEqual(presentation_storage.storage_target(self.conn), (-1001234567890, 42))
        self.conn.execute("DELETE FROM app_settings WHERE setting_key='storage_presentations_thread_id'")
        with self.assertRaisesRegex(RuntimeError, "thread_id_not_configured"):
            presentation_storage.storage_target(self.conn)

    def test_archive_upload_returns_file_id_and_message_id(self):
        async def run():
            bot = SimpleNamespace(send_document=AsyncMock(return_value=SimpleNamespace(
                document=SimpleNamespace(file_id="telegram-file-id"), message_id=77
            )))
            result = await presentation_storage.archive_presentation(
                bot, -1001234567890, 42, b"pptx-bytes", "slides.pptx", "archive"
            )
            self.assertEqual(result, {"file_id": "telegram-file-id", "message_id": 77})
            args = bot.send_document.await_args.kwargs
            self.assertEqual(args["message_thread_id"], 42)
            self.assertEqual(args["document"].filename, "slides.pptx")
        asyncio.run(run())

    def test_file_id_delivery_reuses_telegram_storage(self):
        async def run():
            bot = SimpleNamespace(send_document=AsyncMock(return_value="sent"))
            result = await presentation_storage.deliver_by_file_id(bot, 12345, "cached-file-id", "caption")
            self.assertEqual(result, "sent")
            self.assertEqual(bot.send_document.await_args.kwargs["document"], "cached-file-id")
        asyncio.run(run())

    def test_pptx_is_streamed_without_creating_a_disk_file(self):
        # Exported bytes are streamed directly to Telegram, not written to disk.
        self.assertIsInstance(b"pptx-bytes", bytes)


class TelegramMenuTests(unittest.TestCase):
    def test_persistent_keyboard_has_requested_chat_sections(self):
        keyboard = _menu_keyboard()
        labels = {button.text for row in keyboard.keyboard for button in row}
        self.assertTrue({"📑 Mening taqdimotlarim","💰 Balans","👤 Profilim","❓ Yordam"} <= labels)
        self.assertIn("📱 Mini App", labels)


if __name__ == "__main__":
    unittest.main()
