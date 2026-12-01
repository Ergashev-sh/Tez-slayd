"""Atomic approval tests for manually reviewed UZS payments."""

import json
import sqlite3
import unittest

from src.manual_payments import approve_payment_transaction


class ManualPaymentApprovalTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
            CREATE TABLE users (
                telegram_id INTEGER PRIMARY KEY,
                balance_uzs INTEGER NOT NULL DEFAULT 0,
                username TEXT
            );
            CREATE TABLE manual_payments (
                payment_id TEXT PRIMARY KEY,
                telegram_id INTEGER NOT NULL,
                amount INTEGER NOT NULL,
                order_data TEXT NOT NULL,
                status TEXT NOT NULL,
                reviewed_at TEXT,
                reviewed_by INTEGER
            );
            CREATE TABLE miniapp_subscription_plans (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                presentations INTEGER NOT NULL,
                price INTEGER NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE miniapp_subscriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER NOT NULL UNIQUE,
                plan_id TEXT NOT NULL,
                started_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                presentation_limit INTEGER NOT NULL,
                used_count INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'active'
            );
        """)
        self.conn.execute(
            "INSERT INTO users(telegram_id,balance_uzs,username) VALUES (7001,1000,'student')"
        )

    def tearDown(self):
        self.conn.close()

    def _payment(self, payment_id, amount, order):
        self.conn.execute(
            "INSERT INTO manual_payments(payment_id,telegram_id,amount,order_data,status) "
            "VALUES (?,?,?,?,'pending_review')",
            (payment_id, 7001, amount, json.dumps(order)),
        )

    def test_topup_approval_updates_status_and_balance_atomically(self):
        self._payment("topup-1", 5000, {"action": "topup"})
        result = approve_payment_transaction(self.conn, "topup-1", 99)
        self.assertTrue(result["ok"])
        self.assertEqual(result["balance"], 6000)
        row = self.conn.execute(
            "SELECT status,reviewed_by FROM manual_payments WHERE payment_id='topup-1'"
        ).fetchone()
        self.assertEqual(row["status"], "approved")
        self.assertEqual(row["reviewed_by"], 99)

    def test_subscription_price_mismatch_does_not_approve_payment(self):
        self._payment("sub-1", 35000, {"action": "subscription", "plan_id": "standard"})
        self.conn.execute(
            "INSERT INTO miniapp_subscription_plans(id,name,presentations,price) "
            "VALUES ('standard','Standart',10,40000)"
        )
        result = approve_payment_transaction(self.conn, "sub-1", 99)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "plan_price_changed")
        status = self.conn.execute(
            "SELECT status FROM manual_payments WHERE payment_id='sub-1'"
        ).fetchone()[0]
        self.assertEqual(status, "pending_review")
        count = self.conn.execute("SELECT COUNT(*) FROM miniapp_subscriptions").fetchone()[0]
        self.assertEqual(count, 0)

    def test_subscription_approval_and_payment_status_are_atomic(self):
        self._payment("sub-2", 35000, {"action": "subscription", "plan_id": "standard"})
        self.conn.execute(
            "INSERT INTO miniapp_subscription_plans(id,name,presentations,price) "
            "VALUES ('standard','Standart',10,35000)"
        )
        result = approve_payment_transaction(self.conn, "sub-2", 99)
        self.assertTrue(result["ok"])
        self.assertEqual(result["plan"]["name"], "Standart")
        row = self.conn.execute(
            "SELECT status FROM manual_payments WHERE payment_id='sub-2'"
        ).fetchone()
        subscription = self.conn.execute(
            "SELECT plan_id,presentation_limit,status FROM miniapp_subscriptions WHERE telegram_id=7001"
        ).fetchone()
        self.assertEqual(row["status"], "approved")
        self.assertEqual(tuple(subscription), ("standard", 10, "active"))

    def test_subscription_renewal_preserves_remaining_days(self):
        self._payment("sub-renew", 35000, {"action": "subscription", "plan_id": "standard"})
        self.conn.execute(
            "INSERT INTO miniapp_subscription_plans(id,name,presentations,price) "
            "VALUES ('standard','Standart',10,35000)"
        )
        self.conn.execute(
            "INSERT INTO miniapp_subscriptions(telegram_id,plan_id,started_at,expires_at,presentation_limit,used_count,status) "
            "VALUES (7001,'standard',date('now','-20 days'),date('now','+10 days'),10,6,'active')"
        )
        result = approve_payment_transaction(self.conn, "sub-renew", 99)
        self.assertTrue(result["ok"])
        row = self.conn.execute(
            "SELECT started_at,expires_at,presentation_limit,used_count FROM miniapp_subscriptions WHERE telegram_id=7001"
        ).fetchone()
        expected_start = self.conn.execute("SELECT date('now','-20 days')").fetchone()[0]
        expected_expiry = self.conn.execute("SELECT date('now','+40 days')").fetchone()[0]
        self.assertEqual(row["started_at"], expected_start)
        self.assertEqual(row["expires_at"], expected_expiry)
        self.assertEqual(row["presentation_limit"], 10)
        self.assertEqual(row["used_count"], 0)

    def test_duplicate_approval_cannot_credit_balance_twice(self):
        self._payment("topup-2", 5000, {"action": "topup"})
        first = approve_payment_transaction(self.conn, "topup-2", 99)
        second = approve_payment_transaction(self.conn, "topup-2", 100)
        self.assertTrue(first["ok"])
        self.assertFalse(second["ok"])
        self.assertEqual(
            self.conn.execute("SELECT balance_uzs FROM users WHERE telegram_id=7001").fetchone()[0],
            6000,
        )


    def test_channel_check_requires_membership_in_every_required_channel(self):
        import asyncio
        from types import SimpleNamespace
        from src.manual_payments import all_required_channels_joined

        class FakeBot:
            async def get_chat_member(self, chat_id, user_id):
                return SimpleNamespace(status="member" if chat_id == "@one" else "left")

        channels = [
            {"chat_id": "@one", "title": "Birinchi kanal"},
            {"chat_id": "@two", "title": "Ikkinchi kanal"},
        ]
        joined, missing = asyncio.run(all_required_channels_joined(FakeBot(), 7001, channels))
        self.assertFalse(joined)
        self.assertEqual(missing, ["Ikkinchi kanal"])

    def test_channel_check_does_not_grant_membership_when_telegram_api_fails(self):
        import asyncio
        from types import SimpleNamespace
        from src.manual_payments import all_required_channels_joined

        class FakeBot:
            async def get_chat_member(self, chat_id, user_id):
                raise RuntimeError("Telegram API unavailable")

        joined, missing = asyncio.run(all_required_channels_joined(
            FakeBot(), 7001, [{"chat_id": "@private", "title": "Yopiq kanal"}]
        ))
        self.assertFalse(joined)
        self.assertEqual(missing, ["Yopiq kanal"])

    def test_legacy_presentation_payment_is_credited_to_wallet(self):
        self._payment("presentation-1", 4000, {"action": "presentation", "topic": "Test"})
        result = approve_payment_transaction(self.conn, "presentation-1", 99)
        self.assertTrue(result["ok"])
        self.assertEqual(result["action"], "presentation")
        self.assertEqual(result["balance"], 5000)


if __name__ == "__main__":
    unittest.main()
