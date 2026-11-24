from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import src.billing as billing


class ClickWalletTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        database = Path(self.temp.name) / "billing.sqlite3"
        self.settings = SimpleNamespace(
            click_service_id="12345",
            click_merchant_id="67890",
            click_secret_key="test-secret",
            public_base_url="https://example.test",
            resolved_database_path=lambda: database,
        )
        self.settings_patch = patch.object(billing, "settings", self.settings)
        self.settings_patch.start()
        billing.init_billing_schema()

    def tearDown(self) -> None:
        self.settings_patch.stop()
        self.temp.cleanup()

    def signed_payload(self, *, action: int, order_id: str, click_id: str, amount: str, **extra):
        data = {
            "click_trans_id": click_id,
            "service_id": "12345",
            "merchant_trans_id": order_id,
            "amount": amount,
            "action": str(action),
            "sign_time": "2026-11-24 20:00:00",
            **extra,
        }
        data["sign_string"] = billing._expected_signature(data, action)
        return data

    def test_click_complete_credits_wallet_once(self) -> None:
        order_id, checkout = billing.create_topup_order(700001, 10_000)
        self.assertIn("my.click.uz/services/pay", checkout)

        prepare = self.signed_payload(
            action=0,
            order_id=order_id,
            click_id="click-transaction-1",
            amount="10000.00",
            click_paydoc_id="paydoc-1",
        )
        prepared = billing.click_prepare(prepare)
        self.assertEqual(prepared["error"], 0)
        prepare_id = prepared["merchant_prepare_id"]

        complete = self.signed_payload(
            action=1,
            order_id=order_id,
            click_id="click-transaction-1",
            amount="10000.00",
            merchant_prepare_id=str(prepare_id),
            error="0",
        )
        first = billing.click_complete(complete)
        second = billing.click_complete(complete)
        self.assertEqual(first["error"], 0)
        self.assertEqual(second["error"], -4)
        self.assertEqual(billing.get_wallet_summary(700001)["balance_uzs"], 10_000)

        conn = billing._connect()
        try:
            ledger_count = conn.execute(
                "SELECT COUNT(*) FROM wallet_transactions WHERE external_ref=?",
                ("click:click-transaction-1",),
            ).fetchone()[0]
            self.assertEqual(ledger_count, 1)
        finally:
            conn.close()

    def test_bad_signature_does_not_prepare_payment(self) -> None:
        order_id, _ = billing.create_topup_order(700002, 5_000)
        payload = self.signed_payload(
            action=0,
            order_id=order_id,
            click_id="click-transaction-2",
            amount="5000.00",
        )
        payload["sign_string"] = "0" * 32
        result = billing.click_prepare(payload)
        self.assertEqual(result["error"], -1)
        self.assertEqual(billing.get_wallet_summary(700002)["balance_uzs"], 0)

    def test_interrupted_website_order_is_refunded_on_recovery(self) -> None:
        conn = billing._connect()
        try:
            conn.execute(
                "INSERT INTO wallets(telegram_id,balance_uzs) VALUES(?,?)",
                (700005, 10_000),
            )
            conn.execute(
                """
                CREATE TABLE presentation_requests(
                    id INTEGER PRIMARY KEY,
                    telegram_id INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    finished_at TEXT,
                    error_message TEXT
                )
                """
            )
            conn.commit()
        finally:
            conn.close()

        order = billing.create_presentation_order(
            700005, "Tarixiy obidalar", 10, "simple", "academic"
        )
        conn = billing._connect()
        try:
            conn.execute(
                "INSERT INTO presentation_requests(id,telegram_id,status) VALUES(?,?,?)",
                (901, 700005, "processing"),
            )
            conn.execute(
                "UPDATE website_presentation_orders SET status='processing', presentation_request_id=? WHERE id=?",
                (901, order["id"]),
            )
            conn.commit()
        finally:
            conn.close()

        recovered = billing.reconcile_website_orders()
        self.assertEqual(recovered["refunded"], 1)
        self.assertEqual(billing.get_wallet_summary(700005)["balance_uzs"], 10_000)

    def test_cancelled_click_transaction_cannot_be_credited_later(self) -> None:
        order_id, _ = billing.create_topup_order(700004, 5_000)
        prepare = self.signed_payload(
            action=0,
            order_id=order_id,
            click_id="click-transaction-cancelled",
            amount="5000.00",
        )
        prepared = billing.click_prepare(prepare)
        self.assertEqual(prepared["error"], 0)
        prepare_id = prepared["merchant_prepare_id"]

        cancelled = self.signed_payload(
            action=1,
            order_id=order_id,
            click_id="click-transaction-cancelled",
            amount="5000.00",
            merchant_prepare_id=str(prepare_id),
            error="-1",
        )
        self.assertEqual(billing.click_complete(cancelled)["error"], -9)

        forged_success_retry = self.signed_payload(
            action=1,
            order_id=order_id,
            click_id="click-transaction-cancelled",
            amount="5000.00",
            merchant_prepare_id=str(prepare_id),
            error="0",
        )
        self.assertEqual(billing.click_complete(forged_success_retry)["error"], -9)
        self.assertEqual(billing.get_wallet_summary(700004)["balance_uzs"], 0)

    def test_failed_presentation_order_refunds_once(self) -> None:
        conn = billing._connect()
        try:
            conn.execute(
                "INSERT INTO wallets(telegram_id,balance_uzs) VALUES(?,?)",
                (700003, 20_000),
            )
            conn.commit()
        finally:
            conn.close()

        order = billing.create_presentation_order(
            700003,
            "Sun'iy intellektning ta'limdagi o'rni",
            10,
            "simple",
            "academic",
        )
        self.assertEqual(order["balance_uzs"], 15_000)
        self.assertTrue(billing.refund_website_order(order["id"], "test failure"))
        self.assertFalse(billing.refund_website_order(order["id"], "duplicate refund"))
        self.assertEqual(billing.get_wallet_summary(700003)["balance_uzs"], 20_000)


if __name__ == "__main__":
    unittest.main()
