"""Regression checks for the Mini App browser-to-API and billing contracts."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import main_bot
import miniapp_routes
import wsgi
from src.billing.wallet import post_wallet_entry


ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "New dizayn" / "src" / "templates" / "preview.html"
BRIDGE = ROOT / "New dizayn" / "src" / "static" / "js" / "miniapp-bridge.js"
SLIDE_JS = ROOT / "New dizayn" / "src" / "static" / "js" / "slide-preview.js"


class MiniAppFrontendContractTests(unittest.TestCase):
    def test_preview_html_loads_the_authenticated_order_bridge(self) -> None:
        source = HTML.read_text(encoding="utf-8")
        self.assertIn('/miniapp/static/js/miniapp-bridge.js', source)
        self.assertIn('../static/css/slide-renderer.css', source)
        self.assertIn('../static/css/slide-themes.css', source)
        self.assertLess(source.index("slide-preview.js"), source.index("miniapp-bridge.js"))
        self.assertEqual(source.count("miniapp-bridge.js"), 1)

    def test_production_generation_uses_native_exporter_not_browser_adapter(self) -> None:
        source = (ROOT / "miniapp_routes.py").read_text(encoding="utf-8")
        self.assertIn("from src.export.pptx_native import export_outline", source)
        self.assertNotIn("from src.export.browser import export_deck", source)

    def test_presentation_create_sends_required_idempotency_key(self) -> None:
        source = BRIDGE.read_text(encoding="utf-8")
        self.assertIn('idempotency_key: pendingOrderRequest.key', source)
        self.assertIn('key: makeIdempotencyKey()', source)
        self.assertIn('api("/api/presentation/create"', source)

    def test_ambiguous_network_failure_reuses_same_order_key(self) -> None:
        source = BRIDGE.read_text(encoding="utf-8")
        self.assertIn('if (error.status && error.status >= 400 && error.status < 500)', source)
        self.assertIn('pendingOrderRequest = null;', source)

    def test_order_key_changes_when_payload_changes(self) -> None:
        source = BRIDGE.read_text(encoding="utf-8")
        self.assertIn('pendingOrderRequest.fingerprint !== requestFingerprint', source)

    def test_bridge_polls_real_order_status_and_frontend_is_pptx_only(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        slide_js = SLIDE_JS.read_text(encoding="utf-8")
        self.assertIn('/api/presentation/status/', bridge)
        for status in ('queued', 'processing', 'sent', 'failed'):
            self.assertIn(f'status === "{status}"', bridge)
        self.assertNotIn("PPTX va PDF", bridge)
        self.assertNotIn("PPTX va PDF", slide_js)
        self.assertNotIn("(+ PDF)", slide_js)

    def test_start_button_is_intercepted_by_real_order_bridge_not_demo_debit(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        slide_js = SLIDE_JS.read_text(encoding="utf-8")
        self.assertIn('event.target.closest("#startGenerateBtn")', bridge)
        self.assertIn("event.stopImmediatePropagation()", bridge)
        self.assertNotIn('addEventListener("click", createDemoOrder)', slide_js)
        self.assertNotIn("balance -= ", slide_js)


class MiniAppBackendRegressionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.original_database_path = main_bot.settings.database_path
        object.__setattr__(
            main_bot.settings, "database_path", Path(self.temp_dir.name) / "miniapp-test.sqlite3"
        )
        main_bot.init_db()
        self.client = wsgi.application.test_client()
        self.auth_patch = patch.object(
            miniapp_routes, "_authenticated_user",
            return_value={"id": 777, "username": "contract-test", "first_name": "Test", "last_name": "User"},
        )
        self.auth_patch.start()
        self.addCleanup(self.auth_patch.stop)
        with main_bot._db_connection() as conn:
            conn.execute(
                "INSERT INTO admins(telegram_id, role, created_at) VALUES (777,'admin',datetime('now'))"
            )

    def tearDown(self) -> None:
        object.__setattr__(main_bot.settings, "database_path", self.original_database_path)

    def test_served_miniapp_contains_exactly_one_order_bridge_script(self) -> None:
        response = self.client.get("/miniapp")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data.count(b"miniapp-bridge.js"), 1)
        self.assertIn(b"/miniapp/static/css/slide-renderer.css", response.data)
        css = self.client.get("/miniapp/static/css/slide-renderer.css")
        self.assertEqual(css.status_code, 200)
        self.assertIn(b".slide", css.data)

    def test_settings_expose_topup_card_fields(self) -> None:
        settings_fields = main_bot.Settings.__dataclass_fields__
        self.assertIn("card_number", settings_fields)
        self.assertIn("card_holder", settings_fields)

    def test_topup_endpoint_returns_payment_id_when_card_is_configured(self) -> None:
        original_number = main_bot.settings.card_number
        original_holder = main_bot.settings.card_holder
        object.__setattr__(main_bot.settings, "card_number", "8600 1234-5678 9012")
        object.__setattr__(main_bot.settings, "card_holder", "TEST CARD HOLDER")
        self.addCleanup(lambda: object.__setattr__(main_bot.settings, "card_number", original_number))
        self.addCleanup(lambda: object.__setattr__(main_bot.settings, "card_holder", original_holder))
        response = self.client.post(
            "/api/wallet/topups", data=json.dumps({"amount_uzs": 5000}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        payment = response.get_json()["payment"]
        self.assertTrue(payment["payment_id"])
        self.assertEqual(response.get_json()["card_number"], "8600123456789012")
        self.assertEqual(response.get_json()["card_holder"], "TEST CARD HOLDER")

    def test_admin_pricing_update_is_immediately_visible_in_miniapp_config(self) -> None:
        response = self.client.put(
            "/api/admin/pricing",
            data=json.dumps({"base_price_uzs": 7000, "extra_slide_uzs": 500}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        config = self.client.get("/api/miniapp/config")
        self.assertEqual(config.status_code, 200)
        pricing = config.get_json()["pricing"]
        self.assertTrue(pricing["configured"])
        self.assertEqual(pricing["base_price_uzs"], 7000)
        self.assertEqual(pricing["extra_slide_uzs"], 500)

    def test_presentation_creation_debits_once_and_enqueues_generation(self) -> None:
        pricing = self.client.put(
            "/api/admin/pricing",
            data=json.dumps({"base_price_uzs": 5000, "extra_slide_uzs": 500}),
            content_type="application/json",
        )
        self.assertEqual(pricing.status_code, 200, pricing.get_json())
        main_bot.upsert_user(777, "contract-test", "Test", "User")
        with main_bot._db_connection() as conn:
            post_wallet_entry(
                conn, 777, 15000, "credit", "test_funding", "test", "release",
                "frontend-contract-funding:777",
            )
        payload = {
            "topic": "Mini App integration regression",
            "slide_count": 10,
            "template_id": "academic-blue",
            "idempotency_key": "frontend-contract-order-0001",
        }
        response = self.client.post(
            "/api/presentation/create", data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 202, response.get_json())
        body = response.get_json()
        self.assertEqual(body["status"], "queued")
        with main_bot._db_connection() as conn:
            balance = conn.execute(
                "SELECT balance_uzs FROM users WHERE telegram_id=777"
            ).fetchone()["balance_uzs"]
            debits = conn.execute(
                "SELECT COUNT(*) FROM wallet_ledger WHERE telegram_id=777 AND direction='debit'"
            ).fetchone()[0]
            jobs = conn.execute(
                "SELECT COUNT(*) FROM generation_jobs"
            ).fetchone()[0]
        self.assertEqual(balance, 10000)
        self.assertEqual(debits, 1)
        self.assertEqual(jobs, 1)


if __name__ == "__main__":
    unittest.main()
