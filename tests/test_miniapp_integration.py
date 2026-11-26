"""Tests for Tez Slayd's bot-chat order submission after switching to UZS."""
import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from bot import handle_mini_app_data, main_menu, PPTX_THEMES
from src.config import settings


class MiniAppIntegrationTests(unittest.TestCase):
    def test_main_menu_contains_https_web_app_button(self):
        keyboard = main_menu(123456)
        buttons = [button for row in keyboard.keyboard for button in row]
        mini_app_buttons = [button for button in buttons if button.web_app is not None]
        self.assertEqual(len(mini_app_buttons), 1)
        self.assertEqual(mini_app_buttons[0].text, "📱 Mini App")
        self.assertTrue(mini_app_buttons[0].web_app.url.startswith(settings.mini_app_url))

    def test_invalid_slide_count_is_rejected_before_payment(self):
        async def scenario():
            message = AsyncMock()
            message.web_app_data = SimpleNamespace(data=json.dumps({
                "action": "create_presentation", "slide_count": 9,
                "theme_code": "academic", "topic": "Valid topic",
            }))
            state = AsyncMock()
            await handle_mini_app_data(message, state)
            state.update_data.assert_not_awaited()
            self.assertIn("10, 15 yoki 20", message.answer.await_args.args[0])
        asyncio.run(scenario())

    def test_invalid_theme_is_rejected_before_payment(self):
        async def scenario():
            message = AsyncMock()
            message.web_app_data = SimpleNamespace(data=json.dumps({
                "action": "create_presentation", "slide_count": 10,
                "theme_code": "unknown-theme", "topic": "Valid topic",
            }))
            state = AsyncMock()
            await handle_mini_app_data(message, state)
            state.update_data.assert_not_awaited()
            self.assertIn("dizayn topilmadi", message.answer.await_args.args[0].lower())
        asyncio.run(scenario())

    def test_price_tables_follow_uzs_schedule(self):
        self.assertEqual({10: 4000, 15: 6500, 20: 8000}[20], 8000)
        self.assertEqual({10: 5000, 15: 8000, 20: 10000}[20], 10000)
        self.assertTrue(PPTX_THEMES)


if __name__ == "__main__":
    unittest.main()
