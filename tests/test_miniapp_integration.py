"""Telegram Mini App launch and route integration tests."""

import asyncio
import json
import re
from urllib.parse import parse_qs, urlsplit
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from bot import main_menu, handle_mini_app_data, successful_stars_payment, PresentationForm, PPTX_THEMES
from src.config import settings
from src.webhook_app import app


@contextmanager
def pending_order_db(connection=None):
    connection = connection or MagicMock()
    connection.execute.return_value.fetchone.return_value = None
    yield connection


class MiniAppIntegrationTests(unittest.TestCase):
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

    def test_mini_app_submission_creates_bot_chat_stars_invoice(self):
        async def scenario():
            message = AsyncMock()
            message.from_user.id = 123
            message.from_user.username = "tester"
            message.chat.id = 123
            message.web_app_data = SimpleNamespace(data=json.dumps({
                "action": "create_presentation", "slide_count": 20, "design_type": "simple",
                "theme_code": "academic", "topic": "Sun’iy intellekt va ta’lim",
            }))
            state = AsyncMock()
            connection = MagicMock()
            with patch("bot.get_db", side_effect=lambda: pending_order_db(connection)):
                await handle_mini_app_data(message, state)
            message.bot.send_invoice.assert_awaited_once()
            invoice = message.bot.send_invoice.await_args.kwargs
            self.assertEqual(invoice["chat_id"], 123)
            self.assertEqual(invoice["currency"], "XTR")
            self.assertEqual(invoice["provider_token"], "")
            self.assertEqual(invoice["prices"][0].amount, 35)
            self.assertTrue(invoice["payload"].startswith("tezslayd:"))
            insert_args = connection.execute.call_args_list[-1].args
            self.assertIn("INSERT INTO star_payments", insert_args[0])
            stored_order = json.loads(insert_args[1][-1])
            self.assertEqual(stored_order["topic"], "Sun’iy intellekt va ta’lim")
            self.assertEqual(stored_order["slide_count"], 20)
            self.assertIn("Telegram Stars hisobini to‘lang", message.answer.await_args.args[0])
            state.update_data.assert_not_awaited()

        asyncio.run(scenario())

    def test_successful_bot_stars_payment_starts_presentation_generation(self):
        async def scenario():
            message = AsyncMock()
            message.from_user.id = 123
            message.from_user.username = "tester"
            message.successful_payment = SimpleNamespace(
                currency="XTR", invoice_payload="tezslayd:payment-1",
                telegram_payment_charge_id="charge-1", total_amount=15,
            )
            order = {
                "slide_count": 10, "design_type": "simple", "template_code": "standard",
                "template_name": "Standart · Minimal", "theme_code": "minimal",
                "topic": "Sinov mavzusi", "author": None, "group": None, "template_id": None,
            }
            connection = MagicMock()
            connection.execute.return_value.fetchone.return_value = {
                "telegram_id": 123, "amount": 15, "currency": "XTR",
                "status": "pending", "order_data": json.dumps(order),
            }
            @contextmanager
            def database():
                yield connection
            state = AsyncMock()
            with patch("bot.get_db", side_effect=database), patch("bot.save_request", new_callable=AsyncMock) as save_request:
                await successful_stars_payment(message, state)
            self.assertEqual(state.update_data.await_args.kwargs["submission_source"], "mini_app")
            self.assertEqual(state.update_data.await_args.kwargs["topic"], "Sinov mavzusi")
            save_request.assert_awaited_once()
            self.assertEqual(save_request.await_args.args[2], None)
            self.assertEqual(save_request.await_args.args[6], None)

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
                "action": "create_presentation", "slide_count": 9,
                "theme_code": "academic", "topic": "Valid topic",
            }))
            state = AsyncMock()
            await handle_mini_app_data(message, state)
            state.update_data.assert_not_awaited()
            self.assertIn("10, 15 yoki 20", message.answer.await_args.args[0])

        import asyncio
        asyncio.run(scenario())

    def test_mini_app_only_offers_supported_slide_counts(self):
        body = app.test_client().get("/miniapp").get_data(as_text=True)
        self.assertIn('<option value="10" selected>10 ta slayd</option>', body)
        self.assertIn('<option value="15">15 ta slayd</option>', body)
        self.assertIn('<option value="20">20 ta slayd</option>', body)
        self.assertNotIn('<option value="12">12 ta slayd</option>', body)
        self.assertNotIn('data-count="12"', body)

    def test_mini_app_form_is_accessible_and_mobile_ready(self):
        client = app.test_client()
        response = client.get("/miniapp")
        body = response.get_data(as_text=True)
        self.assertIn('for="slide-count"', body)
        self.assertIn('data-step="3"', body)
        self.assertNotIn('data-step="4"', body)
        self.assertIn("Botga yuborish", body)
        self.assertNotIn("prev-page", body)
        self.assertNotIn("next-page", body)
        self.assertIn("progress-fill", body)
        self.assertIn("Botga yuborish", body)
        self.assertIn('for="topic"', body)
        self.assertIn('id="topic-help"', body)
        self.assertIn('aria-describedby="topic-help"', body)
        self.assertIn("viewport-fit=cover", body)
        from pathlib import Path
        css = Path("src/static/css/miniapp.css").read_text(encoding="utf-8")
        self.assertIn("slide-themes.css", body)
        self.assertIn("miniapp.css", body)
        self.assertIn("focus-visible", css)
        self.assertIn("@media(max-width:680px)", css)

    def test_mini_app_javascript_sends_selected_theme_and_slide_count(self):
        from pathlib import Path
        script = Path("src/static/js/slide-preview.js").read_text(encoding="utf-8")
        self.assertIn("app.sendData(encoded)", script)
        self.assertIn("JSON.stringify(payload)", script)
        self.assertIn("slide_count:count()", script)
        self.assertNotIn("PAGE_SIZE", script)
        self.assertIn("items.forEach(item=>", script)
        self.assertIn("payload.theme_code=selected.code", script)
        self.assertIn("payload.template_id=selected.id", script)
        self.assertIn("create_presentation", script)

    def test_mini_app_preview_renders_the_selected_slide_count(self):
        from pathlib import Path
        script = Path("src/static/js/slide-preview.js").read_text(encoding="utf-8")
        self.assertIn("function appendPreviewSlides()", script)
        self.assertIn("function renderThemeSlides()", script)
        self.assertIn("modalPreview.dataset.nextSlide", script)
        self.assertIn("loading=", script)
        self.assertIn("/slides/", script)
        self.assertIn('slideCount.addEventListener("change"', script)

    def test_mini_app_submission_keeps_user_topic_in_bot_invoice_order(self):
        async def scenario():
            message = AsyncMock()
            message.from_user.id = 123
            message.from_user.username = None
            message.chat.id = 123
            topic = "<script>alert(1)</script>"
            message.web_app_data = SimpleNamespace(data=json.dumps({
                "action": "create_presentation", "slide_count": 10, "design_type": "simple",
                "theme_code": "minimal", "topic": topic,
            }))
            connection = MagicMock()
            with patch("bot.get_db", side_effect=lambda: pending_order_db(connection)):
                await handle_mini_app_data(message, AsyncMock())
            message.bot.send_invoice.assert_awaited_once()
            self.assertEqual(message.bot.send_invoice.await_args.kwargs["prices"][0].amount, 15)
            stored_order = json.loads(connection.execute.call_args_list[-1].args[1][-1])
            self.assertEqual(stored_order["topic"], topic)

        asyncio.run(scenario())

    def test_mini_app_submission_rejects_unsupported_twelve_slide_format(self):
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
            self.assertIn("10, 15 yoki 20", message.answer.await_args.args[0])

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
        self.assertIn(".vertical-slides-list", css)

    def test_preview_api_serves_all_themes_and_sample_slides(self):
        client = app.test_client()
        for theme_code in PPTX_THEMES:
            for slide_count in (10, 15, 20):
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
            ("/static/css/miniapp.css", "text/css", b".wizard-shell"),
            ("/static/css/slide-themes.css", "text/css", b".slide"),
            ("/static/js/slide-preview.js", "javascript", b"loadCatalog"),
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
        self.assertIn("Tez Slayd Mini App", body)
        self.assertIn("20261125-bluebrand2", body)
        self.assertIn("js/slide-preview.js", body)
        self.assertIn("telegram-web-app.js", body)


if __name__ == "__main__":
    unittest.main()
