"""Regression tests for the Telegram chat admin child-router."""
from __future__ import annotations

import asyncio
import sqlite3
import tempfile
import unittest
import zipfile
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import main_bot
from miniapp_only_router import open_admin_menu
from src.billing import wallet
from src.bot import admin_chat
from src.templates import builtin, catalog


class AdminChatTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("""CREATE TABLE users (
            telegram_id INTEGER PRIMARY KEY, username TEXT,
            first_name TEXT NOT NULL DEFAULT '', last_name TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL, last_seen_at TEXT NOT NULL
        )""")
        self.conn.execute(
            "INSERT INTO users(telegram_id,created_at,last_seen_at) VALUES(123,'2026-12-09','2026-12-09')"
        )
        wallet.ensure_wallet_schema(self.conn)
        self._db_patch = patch.object(admin_chat, "_db", self._db)
        self._db_patch.start()

    def tearDown(self):
        self._db_patch.stop()
        self.conn.close()

    @contextmanager
    def _db(self):
        yield self.conn

    def test_regular_user_is_denied_from_admin_command(self):
        message = SimpleNamespace(
            from_user=SimpleNamespace(id=987654),
            answer=AsyncMock(),
        )
        with patch.object(main_bot, "settings", SimpleNamespace(admin_id=123)):
            with patch.object(admin_chat, "is_admin", new=AsyncMock(return_value=False)):
                asyncio.run(open_admin_menu(message))
        message.answer.assert_awaited_once_with("Bu bo‘lim faqat administrator uchun.")

    def test_admin_payment_callback_credits_ledger_and_balance(self):
        payment = wallet.create_topup(self.conn, 123, 7000)
        wallet.attach_receipt(self.conn, payment["payment_id"], 123, "telegram-file-id")
        callback = SimpleNamespace(
            data=f"adm_pay:ok:{payment['payment_id']}",
            from_user=SimpleNamespace(id=456),
            message=SimpleNamespace(edit_caption=AsyncMock(), chat=SimpleNamespace(id=456)),
            bot=SimpleNamespace(send_message=AsyncMock()),
            answer=AsyncMock(),
        )
        with patch.object(admin_chat, "require_admin", new=AsyncMock(return_value=True)):
            asyncio.run(admin_chat.payment_action(callback, AsyncMock()))
        balance = self.conn.execute(
            "SELECT balance_uzs FROM users WHERE telegram_id=123"
        ).fetchone()["balance_uzs"]
        ledger = self.conn.execute(
            "SELECT amount_uzs,direction,reason FROM wallet_ledger WHERE reference_id=?",
            (payment["payment_id"],),
        ).fetchone()
        self.assertEqual(balance, 7000)
        self.assertEqual(tuple(ledger), (7000, "credit", "manual_topup"))
        callback.message.edit_caption.assert_awaited_once()
        callback.bot.send_message.assert_awaited_once()

    def test_warehouse_group_connection_persists_app_setting(self):
        message = SimpleNamespace(
            from_user=SimpleNamespace(id=456),
            text=None,
            forward_from_chat=SimpleNamespace(id=-1001234567890),
            bot=SimpleNamespace(
                id=999,
                get_chat=AsyncMock(return_value=SimpleNamespace(title="Tez Slayd Ombor")),
                get_chat_member=AsyncMock(return_value=SimpleNamespace(status="administrator")),
                send_message=AsyncMock(),
                send_document=AsyncMock(),
            ),
            answer=AsyncMock(),
        )
        state = SimpleNamespace(clear=AsyncMock())
        with patch.object(admin_chat, "require_admin", new=AsyncMock(return_value=True)):
            asyncio.run(admin_chat.warehouse_group_received(message, state))
        value = self.conn.execute(
            "SELECT setting_value FROM app_settings WHERE setting_key='warehouse_chat_id'"
        ).fetchone()["setting_value"]
        self.assertEqual(value, "-1001234567890")
        message.bot.send_document.assert_awaited_once()
        state.clear.assert_awaited_once()

    def test_stale_queued_order_is_listed_with_retry_button(self):
        self.conn.execute("""CREATE TABLE miniapp_orders (
            id INTEGER PRIMARY KEY, telegram_id INTEGER, topic TEXT, slide_count INTEGER,
            template_name TEXT, amount_uzs INTEGER, status TEXT, created_at TEXT,
            updated_at TEXT, error_message TEXT
        )""")
        self.conn.execute("""INSERT INTO miniapp_orders
            (id,telegram_id,topic,slide_count,template_name,amount_uzs,status,created_at,updated_at)
            VALUES(1,123,'Test mavzu',10,'Academic',5000,'queued',
                   '2026-12-09T00:00:00+00:00','2026-12-09T00:00:00+00:00')""")
        message = SimpleNamespace(answer=AsyncMock())
        with patch.object(admin_chat, "_ensure", lambda conn: None):
            asyncio.run(admin_chat.show_orders(message))
        self.assertGreaterEqual(message.answer.await_count, 2)
        first_call = message.answer.await_args_list[0]
        self.assertIsNotNone(first_call.kwargs.get("reply_markup"))


    def test_warehouse_templates_command_replies_in_same_forum_topic(self):
        message = SimpleNamespace(
            chat=SimpleNamespace(id=-1001234567890, type="supergroup"),
            message_thread_id=77,
            text="/ombor_mavzu@TezSlayd_roBot templates",
            from_user=SimpleNamespace(id=456),
            bot=SimpleNamespace(send_message=AsyncMock()),
        )
        rows = [{"display_name": "Academic", "template_id": "academic-blue", "status": "active"}]
        with patch.object(admin_chat, "is_admin", new=AsyncMock(return_value=True)):
            with patch.object(catalog, "list_packages", return_value=rows):
                asyncio.run(admin_chat.warehouse_topic_command(message))
        message.bot.send_message.assert_awaited_once()
        kwargs = message.bot.send_message.await_args.kwargs
        self.assertEqual(kwargs["chat_id"], -1001234567890)
        self.assertEqual(kwargs["message_thread_id"], 77)
        self.assertIn("academic-blue", kwargs["text"])

    def test_builtin_manifest_validation_and_zip_slip_rejection(self):
        repo_root = Path(__file__).resolve().parents[1]
        manifest = builtin.build_manifest("academic-blue")
        self.assertEqual(catalog.validate_manifest(manifest, repo_root), [])
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "bad.zip"
            destination = Path(tmp) / "out"
            destination.mkdir()
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("../escape.txt", "not allowed")
            with self.assertRaisesRegex(ValueError, "xavfli yo‘l"):
                admin_chat._safe_extract_zip(archive, destination)
            self.assertFalse((Path(tmp) / "escape.txt").exists())


if __name__ == "__main__":
    unittest.main()
