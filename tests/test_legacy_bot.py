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
                "📱 Mini App",
                "📁 Mening taqdimotlarim",
                "💰 Balansim",
                "👤 Profilim",
                "ℹ️ Yordam",
            ],
        )

    def test_template_upload_claim_is_idempotent(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            with patch.object(bot, "DB_PATH", Path(directory) / "template-jobs.sqlite3"):
                bot.init_db()
                first = bot._claim_template_upload("telegram-file-unique", 12345)
                second = bot._claim_template_upload("telegram-file-unique", 12345)
                self.assertEqual(first, "claimed")
                self.assertEqual(second, "processing")
                bot._finish_template_upload("telegram-file-unique", "completed", template_id=7)
                third = bot._claim_template_upload("telegram-file-unique", 12345)
                self.assertEqual(third, "completed")

    def test_template_upload_failed_job_can_be_retried(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            with patch.object(bot, "DB_PATH", Path(directory) / "template-retry.sqlite3"):
                bot.init_db()
                self.assertEqual(bot._claim_template_upload("retry-file", 12345), "claimed")
                bot._finish_template_upload("retry-file", "failed", error_message="temporary error")
                self.assertEqual(bot._claim_template_upload("retry-file", 12345), "claimed")

    def test_slide_count_keyboard_offers_every_supported_count(self):
        labels = _button_texts(bot.slide_keyboard())
        self.assertEqual(
            labels,
            [*(f"📄 {count} ta" for count in range(10, 26)), "✖️ Bekor qilish"],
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

    def test_startup_recovery_marks_interrupted_jobs_failed(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            with patch.object(bot, "DB_PATH", Path(directory) / "recovery.sqlite3"):
                bot.init_db()
                with bot.get_db() as conn:
                    conn.execute(
                        "INSERT INTO presentation_requests "
                        "(telegram_id,slide_count,template_code,template_name,topic,status,started_at) "
                        "VALUES (1,10,'standard','Standart','Uzilgan ish','processing',datetime('now','-90 seconds'))"
                    )
                    conn.execute(
                        "INSERT INTO presentation_requests "
                        "(telegram_id,slide_count,template_code,template_name,topic,status) "
                        "VALUES (2,10,'standard','Standart','Tayyor ish','completed')"
                    )
                recovered = bot.recover_interrupted_requests()
                self.assertEqual(recovered, 1)
                with bot.get_db() as conn:
                    rows = conn.execute(
                        "SELECT status,error_message,duration_seconds FROM presentation_requests ORDER BY id"
                    ).fetchall()
                self.assertEqual(rows[0]["status"], "failed")
                self.assertIn("Server qayta ishga tushgani", rows[0]["error_message"])
                self.assertGreaterEqual(rows[0]["duration_seconds"], 0)
                self.assertEqual(rows[1]["status"], "completed")

    def test_startup_recovery_is_idempotent(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            with patch.object(bot, "DB_PATH", Path(directory) / "recovery.sqlite3"):
                bot.init_db()
                with bot.get_db() as conn:
                    conn.execute(
                        "INSERT INTO presentation_requests "
                        "(telegram_id,slide_count,template_code,template_name,topic,status) "
                        "VALUES (1,10,'standard','Standart','Uzilgan ish','processing')"
                    )
                self.assertEqual(bot.recover_interrupted_requests(), 1)
                self.assertEqual(bot.recover_interrupted_requests(), 0)

    def test_admin_orders_show_status_and_next_page(self):
        async def scenario():
            with bot.get_db() as conn:
                for index in range(12):
                    conn.execute(
                        "INSERT INTO presentation_requests "
                        "(telegram_id,slide_count,template_code,template_name,topic,status,error_message) "
                        "VALUES (?,?,?,?,?,?,?)",
                        (100 + index, 10, "standard", "Standart", f"Mavzu {index}",
                         "failed" if index == 11 else "completed",
                         "Gemini vaqtincha ishlamadi" if index == 11 else None),
                    )
            callback = AsyncMock()
            callback.data = "admin:orders"
            callback.from_user.id = 12345
            with patch.object(bot, "is_admin", return_value=True):
                await bot.admin_callbacks(callback, AsyncMock(), AsyncMock())
            rendered = callback.message.answer.await_args.args[0]
            self.assertIn("BUYURTMALAR TARIXI", rendered)
            self.assertIn("❌ Xatolik", rendered)
            self.assertIn("Gemini vaqtincha ishlamadi", rendered)
            self.assertIn("Sahifa <b>1</b>", rendered)
            markup = callback.message.answer.await_args.kwargs["reply_markup"]
            self.assertEqual(markup.inline_keyboard[0][0].callback_data, "admin:orders:page:1")

        self._run_with_test_db(scenario)

    def test_admin_orders_second_page_has_previous_button(self):
        async def scenario():
            with bot.get_db() as conn:
                for index in range(12):
                    conn.execute(
                        "INSERT INTO presentation_requests "
                        "(telegram_id,slide_count,template_code,template_name,topic,status) "
                        "VALUES (?,?,?,?,?,?)",
                        (100 + index, 15, "standard", "Standart", f"Mavzu {index}", "completed"),
                    )
            callback = AsyncMock()
            callback.data = "admin:orders:page:1"
            callback.from_user.id = 12345
            with patch.object(bot, "is_admin", return_value=True):
                await bot.admin_callbacks(callback, AsyncMock(), AsyncMock())
            rendered = callback.message.answer.await_args.args[0]
            self.assertIn("Sahifa <b>2</b>", rendered)
            self.assertIn("Mavzu 1", rendered)
            markup = callback.message.answer.await_args.kwargs["reply_markup"]
            self.assertEqual(markup.inline_keyboard[0][0].callback_data, "admin:orders:page:0")

        self._run_with_test_db(scenario)

    def test_admin_orders_reject_negative_page(self):
        async def scenario():
            callback = AsyncMock()
            callback.data = "admin:orders:page:-1"
            callback.from_user.id = 12345
            with patch.object(bot, "is_admin", return_value=True):
                await bot.admin_callbacks(callback, AsyncMock(), AsyncMock())
            callback.answer.assert_awaited_once_with()
            callback.message.answer.assert_awaited_once_with("Sahifa raqami noto‘g‘ri.")

        self._run_with_test_db(scenario)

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


    def _run_with_test_db(self, callback):
        import tempfile
        from pathlib import Path

        async def run():
            with tempfile.TemporaryDirectory() as directory:
                with patch.object(bot, "DB_PATH", Path(directory) / "test.sqlite3"):
                    bot.init_db()
                    return await callback()

        return asyncio.run(run())

    def test_archived_presentation_cannot_be_opened_by_another_user(self):
        async def scenario():
            with bot.get_db() as conn:
                conn.execute(
                    "INSERT INTO archived_files(telegram_id,request_id,file_type,telegram_file_id,caption) "
                    "VALUES (?,?,?,?,?)",
                    (111, 7, "presentation", "secret-file-id", "Mavzu: Maxfiy"),
                )
            callback = AsyncMock()
            callback.data = "myfile:1"
            callback.from_user.id = 222
            await bot.resend_user_presentation(callback)
            callback.message.answer_document.assert_not_awaited()
            self.assertIn("sizga tegishli emas", callback.message.answer.await_args.args[0])

        self._run_with_test_db(scenario)

    def test_user_can_resend_only_their_own_presentation(self):
        async def scenario():
            with bot.get_db() as conn:
                conn.execute(
                    "INSERT INTO archived_files(telegram_id,request_id,file_type,telegram_file_id,caption) "
                    "VALUES (?,?,?,?,?)",
                    (111, 7, "presentation", "owned-file-id", "Taqdimot #7"),
                )
            callback = AsyncMock()
            callback.data = "myfile:1"
            callback.from_user.id = 111
            await bot.resend_user_presentation(callback)
            callback.message.answer_document.assert_awaited_once_with(
                "owned-file-id", caption="Taqdimot #7"
            )

        self._run_with_test_db(scenario)

    def test_user_cannot_resend_non_presentation_archive_item(self):
        async def scenario():
            with bot.get_db() as conn:
                conn.execute(
                    "INSERT INTO archived_files(telegram_id,request_id,file_type,telegram_file_id,caption) "
                    "VALUES (?,?,?,?,?)",
                    (111, 7, "template", "template-file-id", "Template"),
                )
            callback = AsyncMock()
            callback.data = "myfile:1"
            callback.from_user.id = 111
            await bot.resend_user_presentation(callback)
            callback.message.answer_document.assert_not_awaited()
            self.assertIn("topilmadi", callback.message.answer.await_args.args[0])

        self._run_with_test_db(scenario)

    def test_presentation_history_is_limited_to_latest_ten(self):
        async def scenario():
            with bot.get_db() as conn:
                for index in range(12):
                    conn.execute(
                        "INSERT INTO archived_files(telegram_id,request_id,file_type,telegram_file_id,caption) "
                        "VALUES (?,?,?,?,?)",
                        (111, index + 1, "presentation", f"file-{index}", f"Taqdimot #{index + 1}"),
                    )
            message = AsyncMock()
            message.from_user.id = 111
            await bot.my_presentations(message)
            markup = message.answer.await_args.kwargs["reply_markup"]
            self.assertEqual(len(markup.inline_keyboard), 11)
            labels = [row[0].text for row in markup.inline_keyboard[:10]]
            self.assertIn("#12", labels[0])
            self.assertIn("#3", labels[-1])
            self.assertEqual(markup.inline_keyboard[-1][0].callback_data, "myfiles:page:1")

        self._run_with_test_db(scenario)

    def test_history_second_page_loads_older_presentations(self):
        async def scenario():
            with bot.get_db() as conn:
                for index in range(12):
                    conn.execute(
                        "INSERT INTO archived_files(telegram_id,request_id,file_type,telegram_file_id,caption) "
                        "VALUES (?,?,?,?,?)",
                        (111, index + 1, "presentation", f"file-{index}", f"Taqdimot #{index + 1}"),
                    )
            callback = AsyncMock()
            callback.data = "myfiles:page:1"
            callback.from_user.id = 111
            await bot.my_presentations_page(callback)
            rendered = callback.message.edit_text.await_args
            self.assertIn("Sahifa: <b>2</b>", rendered.args[0])
            markup = rendered.kwargs["reply_markup"]
            self.assertEqual(len(markup.inline_keyboard), 3)
            self.assertEqual(markup.inline_keyboard[-1][0].callback_data, "myfiles:page:0")
            self.assertEqual(markup.inline_keyboard[0][0].callback_data, "myfile:2")

        self._run_with_test_db(scenario)

    def test_history_rejects_negative_page(self):
        async def scenario():
            callback = AsyncMock()
            callback.data = "myfiles:page:-1"
            callback.from_user.id = 111
            await bot.my_presentations_page(callback)
            callback.message.edit_text.assert_not_awaited()
            callback.answer.assert_awaited_once_with("Sahifa raqami noto‘g‘ri.", show_alert=True)

        self._run_with_test_db(scenario)

        self._run_with_test_db(scenario)

    def test_invalid_archive_callback_id_is_rejected(self):
        async def scenario():
            callback = AsyncMock()
            callback.data = "myfile:not-a-number"
            callback.from_user.id = 111
            await bot.resend_user_presentation(callback)
            callback.message.answer_document.assert_not_awaited()
            self.assertIn("noto‘g‘ri", callback.message.answer.await_args.args[0])

        self._run_with_test_db(scenario)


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
