"""Telegram Mini App launch and route integration tests."""

import unittest

from bot import main_menu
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
