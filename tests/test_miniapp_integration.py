"""Telegram Mini App launch and route integration tests."""

import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from bot import main_menu, handle_mini_app_data, PresentationForm
from src.config import settings
from src.webhook_app import app


class MiniAppIntegrationTests(unittest.TestCase):
    def test_main_menu_contains_https_web_app_button(self):
        keyboard = main_menu(123456)
        buttons = [button for row in keyboard.keyboard for button in row]
        mini_app_buttons = [button for button in buttons if button.web_app is not None]
        self.assertEqual(len(mini_app_buttons), 1)
        self.assertEqual(mini_app_buttons[0].text, "📱 Mini App")
        self.assertEqual(mini_app_buttons[0].web_app.url, settings.mini_app_url)
        self.assertTrue(mini_app_buttons[0].web_app.url.startswith("https://"))

    def test_mini_app_submission_enters_existing_author_step(self):
        async def scenario():
            message = AsyncMock()
            message.web_app_data = SimpleNamespace(data=json.dumps({
                "action": "create_presentation", "slide_count": 20,
                "theme_code": "academic", "topic": "Sun’iy intellekt va ta’lim",
            }))
            state = AsyncMock()
            await handle_mini_app_data(message, state)
            state.clear.assert_awaited_once()
            saved = state.update_data.await_args.kwargs
            self.assertEqual(saved["slide_count"], 20)
            self.assertEqual(saved["theme_code"], "academic")
            self.assertEqual(saved["template_code"], "standard")
            self.assertEqual(saved["topic"], "Sun’iy intellekt va ta’lim")
            state.set_state.assert_awaited_once_with(PresentationForm.author)
            self.assertIn("Buyurtma ma’lumotlari qabul qilindi", message.answer.await_args.args[0])

        import asyncio
        asyncio.run(scenario())

    def test_mini_app_submission_rejects_unknown_theme(self):
        async def scenario():
            message = AsyncMock()
            message.web_app_data = SimpleNamespace(data=json.dumps({
                "action": "create_presentation", "slide_count": 10,
                "theme_code": "unknown", "topic": "Valid topic",
            }))
            state = AsyncMock()
            await handle_mini_app_data(message, state)
            state.update_data.assert_not_awaited()
            self.assertIn("dizayn topilmadi", message.answer.await_args.args[0].lower())

        import asyncio
        asyncio.run(scenario())

    def test_mini_app_submission_rejects_invalid_slide_count(self):
        async def scenario():
            message = AsyncMock()
            message.web_app_data = SimpleNamespace(data=json.dumps({
                "action": "create_presentation", "slide_count": 12,
                "theme_code": "academic", "topic": "Valid topic",
            }))
            state = AsyncMock()
            await handle_mini_app_data(message, state)
            state.update_data.assert_not_awaited()
            self.assertIn("10, 15 yoki 20", message.answer.await_args.args[0])

        import asyncio
        asyncio.run(scenario())

    def test_mini_app_route_serves_design_gallery(self):
        client = app.test_client()
        response = client.get("/miniapp")
        self.assertEqual(response.status_code, 200)
        body = response.get_data(as_text=True)
        self.assertIn("Tez Slayd Mini App", body)
        self.assertIn("slide-preview.js", body)
        self.assertIn("telegram-web-app.js", body)


if __name__ == "__main__":
    unittest.main()
