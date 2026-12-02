"""Telegram Mini App launch and route integration tests."""

import asyncio
import json
import re
from urllib.parse import parse_qs, urlsplit
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from bot import main_menu, handle_mini_app_data, PresentationForm, PPTX_THEMES
from src.config import settings
from src.webhook_app import app


@contextmanager
def pending_order_db(connection=None):
    connection = connection or MagicMock()
    connection.execute.return_value.fetchone.return_value = None
    yield connection


class MiniAppIntegrationTests(unittest.TestCase):
    def test_discount_rounding_matches_atomic_balance_deduction(self):
        from src.manual_payments import calculate_discounted_price
        self.assertEqual(calculate_discounted_price(5, 50), 3)
        self.assertEqual(calculate_discounted_price(3, 50), 2)
        self.assertEqual(calculate_discounted_price(5000, 100), 0)

    def test_retired_stars_invoice_endpoint_returns_gone(self):
        from unittest.mock import patch
        with patch("src.webhook_app._telegram_user", return_value={"id": 123456}):
            response = app.test_client().post(
                "/api/payments/create-invoice",
                json={"slide_count": 12, "design_type": "simple", "theme_code": "academic"},
            )
        self.assertEqual(response.status_code, 410)
        self.assertIn("UZS", response.get_json()["error"])
    def test_imported_mini_app_handler_uses_current_source(self):
        import inspect
        from pathlib import Path
        import bot
        source = inspect.getsource(handle_mini_app_data)
        self.assertEqual(handle_mini_app_data.__module__, "src.manual_payments")
        self.assertEqual(Path(bot.__file__).name, "bot.py")
        self.assertIn("10 tadan 25 tagacha", source)
        self.assertNotIn("Faqat 10, 15 yoki 20", source)

    def test_main_menu_contains_https_web_app_button(self):
        keyboard = main_menu(123456)
        buttons = [button for row in keyboard.keyboard for button in row]
        mini_app_buttons = [button for button in buttons if button.web_app is not None]
        self.assertEqual(len(mini_app_buttons), 1)
        self.assertEqual(mini_app_buttons[0].text, "📱 Mini App")
        launch_url = mini_app_buttons[0].web_app.url
        parsed = urlsplit(launch_url)
        self.assertEqual(f"{parsed.scheme}://{parsed.netloc}{parsed.path}", settings.mini_app_url)
        self.assertTrue(launch_url.startswith("https://"))
        token = parse_qs(parsed.query).get("launch_token", [""])[0]
        self.assertRegex(token, r"^123456\.\d+\.[0-9a-f]{64}$")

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
                "action": "create_presentation", "slide_count": 9,
                "theme_code": "academic", "topic": "Valid topic",
            }))
            state = AsyncMock()
            await handle_mini_app_data(message, state)
            state.update_data.assert_not_awaited()
            self.assertIn("10 tadan 25 tagacha", message.answer.await_args.args[0])

        import asyncio
        asyncio.run(scenario())

    def test_mini_app_only_offers_supported_slide_counts(self):
        body = app.test_client().get("/miniapp").get_data(as_text=True)
        self.assertIn('id="slideCountSlider"', body)
        self.assertIn('min="10"', body)
        self.assertIn('max="25"', body)
        self.assertIn('step="1"', body)

    def test_mini_app_form_is_accessible_and_mobile_ready(self):
        client = app.test_client()
        response = client.get("/miniapp")
        body = response.get_data(as_text=True)
        self.assertIn('data-step="3"', body)
        self.assertNotIn('data-step="4"', body)
        self.assertIn("Taqdimot yaratish", body)
        self.assertNotIn("prev-page", body)
        self.assertNotIn("next-page", body)
        self.assertIn('id="topicInput"', body)
        self.assertIn('placeholder="Masalan:', body)
        self.assertIn('id="charCounter"', body)
        self.assertIn("viewport-fit=cover", body)
        from pathlib import Path
        css = Path("src/static/css/miniapp.css").read_text(encoding="utf-8")
        self.assertIn("slide-themes.css", body)
        self.assertIn("miniapp.css", body)
        self.assertIn(":focus-visible", css)
        self.assertIn("@media", css)

    def test_mini_app_javascript_sends_selected_theme_and_slide_count(self):
        from pathlib import Path
        script = Path("src/static/js/slide-preview.js").read_text(encoding="utf-8")
        self.assertIn("tg.sendData(JSON.stringify(payload))", script)
        self.assertIn("JSON.stringify(payload)", script)
        self.assertIn("slide_count:Number(S.slideCount)", script)
        self.assertIn("payload.theme_code=t.theme_code||t.id", script)
        self.assertIn("payload.template_id=Number(t.template_id||t.id)", script)
        self.assertIn("create_presentation", script)
        self.assertNotIn("state.balance", script)
        self.assertNotIn("runGenerationSimulation", script)

    def test_mini_app_preview_renders_the_selected_slide_count(self):
        from pathlib import Path
        script = Path("src/static/js/slide-preview.js").read_text(encoding="utf-8")
        self.assertIn("function previewSlide()", script)
        self.assertIn("modalSlideCanvas", script)
        self.assertIn("S.modalIndex", script)
        self.assertIn('slideCountSlider").addEventListener("input"', script)

    def test_manual_payment_uses_uzs_and_admin_receipt_review(self):
        from pathlib import Path
        module = Path("src/manual_payments.py").read_text(encoding="utf-8")
        self.assertIn("CREATE TABLE IF NOT EXISTS manual_payments", Path("bot.py").read_text(encoding="utf-8"))
        self.assertIn('payment_cardholder', module)
        self.assertIn('payment_card_number', module)
        self.assertIn('payadmin:approve', module)
        self.assertIn('payadmin:reject', module)
        self.assertIn('rejection_reason', module)
        self.assertIn('so‘m', module)

    def test_mini_app_submission_accepts_twelve_slide_format(self):
        import tempfile
        from pathlib import Path
        import bot

        async def scenario():
            with tempfile.TemporaryDirectory() as directory:
                with patch.object(bot, "DB_PATH", Path(directory) / "miniapp.sqlite3"):
                    bot.init_db()
                    from src.webhook_app import _ensure_miniapp_schema
                    _ensure_miniapp_schema()
                    message = AsyncMock()
                    message.from_user.id = 123456
                    message.from_user.username = "student"
                    message.web_app_data = SimpleNamespace(data=json.dumps({
                        "action": "create_presentation", "slide_count": 12,
                        "theme_code": "academic", "topic": "Valid topic",
                    }))
                    state = AsyncMock()
                    await handle_mini_app_data(message, state)
                    state.update_data.assert_not_awaited()
                    response = message.answer.await_args.args[0]
                    self.assertIn("Balansingiz yetarli emas", response)
                    self.assertNotIn("10 tadan 25 tagacha", response)

        asyncio.run(scenario())

    def test_mini_app_submission_rejects_slide_count_above_25(self):
        async def scenario():
            message = AsyncMock()
            message.web_app_data = SimpleNamespace(data=json.dumps({
                "action": "create_presentation", "slide_count": 26,
                "theme_code": "academic", "topic": "Valid topic",
            }))
            state = AsyncMock()
            await handle_mini_app_data(message, state)
            state.update_data.assert_not_awaited()
            self.assertIn("10 tadan 25 tagacha", message.answer.await_args.args[0])

        asyncio.run(scenario())

    def test_mini_app_submission_rejects_non_integer_slide_count(self):
        async def scenario():
            message = AsyncMock()
            message.web_app_data = SimpleNamespace(data=json.dumps({
                "action": "create_presentation", "slide_count": 10.5,
                "theme_code": "academic", "topic": "Valid topic",
            }))
            state = AsyncMock()
            await handle_mini_app_data(message, state)
            state.update_data.assert_not_awaited()
            self.assertIn("10 tadan 25 tagacha", message.answer.await_args.args[0])

        asyncio.run(scenario())

    def test_mini_app_submission_rejects_oversized_utf8_payload(self):
        async def scenario():
            message = AsyncMock()
            message.web_app_data = SimpleNamespace(data=("😀" * 1100))
            state = AsyncMock()
            await handle_mini_app_data(message, state)
            state.update_data.assert_not_awaited()
            self.assertIn("juda uzun", message.answer.await_args.args[0])

        asyncio.run(scenario())

    def test_preview_catalog_exposes_all_fifteen_builtin_themes(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        client = app.test_client()
        connection = MagicMock()
        connection.execute.return_value.fetchall.return_value = []
        database_context = MagicMock()
        database_context.__enter__.return_value = connection
        database_context.__exit__.return_value = False
        with patch("src.webhook_app.get_db", return_value=database_context):
            response = client.get("/api/design-catalog")
        self.assertEqual(response.status_code, 200)
        catalog = response.get_json()
        themes = catalog["themes"]
        theme_codes = {item["code"] for item in themes}
        theme_names = {item["name"] for item in themes}
        self.assertEqual(len(PPTX_THEMES), 15)
        self.assertEqual(len(themes), 15)
        self.assertEqual(theme_codes, set(PPTX_THEMES))
        self.assertEqual(len(theme_names), 15)
        self.assertNotEqual(theme_names, {"Maximalism"})
        css = (root / "src/static/css/miniapp.css").read_text(encoding="utf-8")
        self.assertIn(".slide-preview-frame", css)

    def test_preview_api_serves_all_themes_and_sample_slides(self):
        client = app.test_client()
        for theme_code in PPTX_THEMES:
            for slide_count in (10, 12, 15, 20, 25):
                for slide_number in (1, 2, slide_count - 2, slide_count - 1, slide_count):
                    with self.subTest(theme=theme_code, slide_count=slide_count, slide_number=slide_number):
                        response = client.get(
                            f"/api/design-catalog/themes/{theme_code}/slides/{slide_number}.svg?count={slide_count}"
                        )
                        self.assertEqual(response.status_code, 200)
                        self.assertIn("<svg", response.get_data(as_text=True))

    def test_mini_app_static_assets_are_served_with_correct_content_types(self):
        client = app.test_client()
        assets = (
            ("/static/css/miniapp.css", "text/css", b".app-shell"),
            ("/static/css/slide-themes.css", "text/css", b".theme-academic-blue"),
            ("/static/js/slide-preview.js", "javascript", b"async function catalog"),
        )
        for path, content_type, marker in assets:
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn(content_type, response.content_type)
                self.assertIn(marker, response.data)

    def test_mini_app_route_serves_design_gallery(self):
        client = app.test_client()
        response = client.get("/miniapp")
        self.assertEqual(response.status_code, 200)
        body = response.get_data(as_text=True)
        self.assertIn("TEZ SLAYD", body)
        self.assertIn("css/miniapp.css", body)
        self.assertIn("js/slide-preview.js", body)
        self.assertIn("telegram-web-app.js", body)


if __name__ == "__main__":
    unittest.main()
