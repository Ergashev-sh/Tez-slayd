"""Regression tests for restored Tez Slayd commands and keyboards."""

import asyncio
import unittest
from unittest.mock import AsyncMock, patch

import bot


def _button_texts(markup):
    rows = getattr(markup, "keyboard", None) or getattr(markup, "inline_keyboard", [])
    return [button.text for row in rows for button in row]


def _callback_data(markup):
    return [
        button.callback_data
        for row in markup.inline_keyboard
        for button in row
        if button.callback_data
    ]


class LegacyBotCompatibilityTests(unittest.TestCase):
    def test_main_menu_restores_all_user_buttons(self):
        labels = _button_texts(bot.main_menu())
        self.assertEqual(
            labels,
            [
                "➕ Yangi taqdimot",
                "📁 Mening taqdimotlarim",
                "👤 Profilim",
                "ℹ️ Yordam",
            ],
        )

    def test_admin_button_is_only_added_for_admin(self):
        with patch.object(bot, "ADMIN_ID", "12345"):
            self.assertNotIn("🛠 Admin panel", _button_texts(bot.main_menu(7)))
            self.assertIn("🛠 Admin panel", _button_texts(bot.main_menu(12345)))

    def test_admin_menu_restores_previous_sections(self):
        callbacks = _callback_data(bot.admin_keyboard())
        for expected in (
            "admin:stats",
            "admin:orders",
            "admin:storage",
            "admin:topics",
            "admin:templates",
            "admin:home",
        ):
            self.assertIn(expected, callbacks)

    def test_template_admin_menu_restores_management_actions(self):
        callbacks = _callback_data(bot.template_admin_keyboard())
        for expected in (
            "admin:template_upload",
            "admin:template_list",
            "admin:template_downloads",
            "admin:template_help",
            "admin:home",
        ):
            self.assertIn(expected, callbacks)

    def test_help_command_uses_real_line_breaks(self):
        message = AsyncMock()
        message.from_user.id = 7
        asyncio.run(bot.command_help_handler(message))
        rendered = message.answer.await_args.args[0]
        self.assertIn("\n", rendered)
        self.assertNotIn("\\n", rendered)


    def _run_admin_action(self, action):
        import tempfile
        from pathlib import Path

        async def run():
            with tempfile.TemporaryDirectory() as directory:
                with patch.object(bot, "DB_PATH", Path(directory) / "test.sqlite3"):
                    bot.init_db()
                    callback = AsyncMock()
                    callback.data = action
                    callback.from_user.id = 12345
                    callback.message.answer = AsyncMock()
                    with patch.object(bot, "is_admin", return_value=True):
                        await bot.admin_callbacks(callback, AsyncMock(), AsyncMock())
                    return callback.message.answer.await_args.args[0]

        return asyncio.run(run())

    def test_admin_capacity_message_uses_real_line_breaks(self):
        rendered = self._run_admin_action("admin:capacity")
        self.assertIn("\n", rendered)
        self.assertNotIn("\\n", rendered)

    def test_admin_monitor_message_uses_real_line_breaks(self):
        rendered = self._run_admin_action("admin:monitor")
        self.assertIn("\n", rendered)
        self.assertNotIn("\\n", rendered)

    def test_admin_capacity_update_message_uses_real_line_breaks(self):
        rendered = self._run_admin_action("admin:capacity:set:3")
        self.assertIn("\n", rendered)
        self.assertNotIn("\\n", rendered)


    def test_template_document_is_rejected_outside_upload_state(self):
        from types import SimpleNamespace

        async def run():
            message = AsyncMock()
            message.from_user.id = 12345
            message.document = SimpleNamespace(file_name="template.pptx", file_size=100)
            state = AsyncMock()
            state.get_state.return_value = None
            telegram_bot = AsyncMock()
            with patch.object(bot, "is_admin", return_value=True):
                await bot.receive_template_file(message, telegram_bot, state)
            telegram_bot.download.assert_not_awaited()
            self.assertIn("avval Admin panel", message.answer.await_args.args[0])

        asyncio.run(run())

    def test_template_document_does_not_interrupt_preview_photo_state(self):
        from types import SimpleNamespace

        async def run():
            message = AsyncMock()
            message.from_user.id = 12345
            message.document = SimpleNamespace(file_name="template.pptx", file_size=100)
            state = AsyncMock()
            state.get_state.return_value = bot.TemplateAdminForm.preview_photo.state
            telegram_bot = AsyncMock()
            with patch.object(bot, "is_admin", return_value=True):
                await bot.receive_template_file(message, telegram_bot, state)
            telegram_bot.download.assert_not_awaited()
            self.assertIn("foto sifatida", message.answer.await_args.args[0])

        asyncio.run(run())

    def test_user_and_admin_command_scopes_are_configured(self):
        fake_bot = AsyncMock()
        with patch.object(bot, "ADMIN_ID", "12345"):
            asyncio.run(bot.configure_bot_commands(fake_bot))

        self.assertEqual(fake_bot.set_my_commands.await_count, 2)
        calls = fake_bot.set_my_commands.await_args_list
        user_commands = {item.command for item in calls[0].kwargs["commands"]}
        admin_commands = {item.command for item in calls[1].kwargs["commands"]}

        self.assertEqual(user_commands, {"start", "help", "cancel"})
        self.assertTrue(
            {"admin", "ombor", "ombor_mavzu", "ombor_holat", "shablonlar"}
            .issubset(admin_commands)
        )


if __name__ == "__main__":
    unittest.main()
