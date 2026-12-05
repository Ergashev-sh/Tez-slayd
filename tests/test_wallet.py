"""Transactional wallet repository tests using isolated SQLite databases."""
import sqlite3
import unittest

from src.billing.wallet import (
    attach_receipt,
    create_topup,
    ensure_wallet_schema,
    post_wallet_entry,
    review_topup,
)


class WalletTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("""
            CREATE TABLE users (
                telegram_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT NOT NULL DEFAULT '',
                last_name TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL
            )
        """)
        self.conn.execute(
            "INSERT INTO users(telegram_id,created_at,last_seen_at) VALUES(123,'now','now')"
        )
        ensure_wallet_schema(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_topup_receipt_and_approval_credit_once(self):
        payment = create_topup(self.conn, 123, 5000)
        self.assertEqual(
            attach_receipt(self.conn, payment["payment_id"], 123, "telegram-file-id"),
            "submitted",
        )
        first = review_topup(self.conn, payment["payment_id"], 900, True)
        second = review_topup(self.conn, payment["payment_id"], 900, True)
        self.assertEqual(first["result"], "approved")
        self.assertEqual(second["result"], "already_reviewed")
        balance = self.conn.execute(
            "SELECT balance_uzs FROM users WHERE telegram_id=123"
        ).fetchone()[0]
        self.assertEqual(balance, 5000)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM wallet_ledger").fetchone()[0], 1)

    def test_same_receipt_cannot_be_reused_for_another_payment(self):
        first = create_topup(self.conn, 123, 5000)
        second = create_topup(self.conn, 123, 9000)
        self.assertEqual(
            attach_receipt(self.conn, first["payment_id"], 123, "telegram-file-a", "stable-photo-id"),
            "submitted",
        )
        self.assertEqual(
            attach_receipt(self.conn, second["payment_id"], 123, "telegram-file-b", "stable-photo-id"),
            "duplicate_receipt",
        )

    def test_receipt_must_belong_to_owner_and_pending_payment(self):
        payment = create_topup(self.conn, 123, 5000)
        self.assertEqual(
            attach_receipt(self.conn, payment["payment_id"], 456, "bad-file"),
            "not_found",
        )
        self.assertEqual(
            attach_receipt(self.conn, payment["payment_id"], 123, "good-file"),
            "submitted",
        )
        self.assertEqual(
            attach_receipt(self.conn, payment["payment_id"], 123, "duplicate-file"),
            "already_submitted",
        )

    def test_rejection_requires_reason_and_never_credits(self):
        payment = create_topup(self.conn, 123, 5000)
        attach_receipt(self.conn, payment["payment_id"], 123, "receipt")
        with self.assertRaises(ValueError):
            review_topup(self.conn, payment["payment_id"], 900, False, "")
        result = review_topup(self.conn, payment["payment_id"], 900, False, "Chek noto‘g‘ri")
        self.assertEqual(result["result"], "rejected")
        self.assertEqual(
            self.conn.execute("SELECT balance_uzs FROM users WHERE telegram_id=123").fetchone()[0],
            0,
        )

    def test_existing_balance_is_migrated_to_opening_ledger_once(self):
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("""
            CREATE TABLE users (
                telegram_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT NOT NULL DEFAULT '',
                last_name TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                balance_uzs INTEGER NOT NULL DEFAULT 0
            )
        """)
        connection.execute(
            "INSERT INTO users(telegram_id,created_at,last_seen_at,balance_uzs) VALUES(321,'now','now',27500)"
        )
        ensure_wallet_schema(connection)
        ensure_wallet_schema(connection)
        rows = connection.execute(
            "SELECT amount_uzs,reason,idempotency_key FROM wallet_ledger WHERE telegram_id=321"
        ).fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["amount_uzs"], 27500)
        self.assertEqual(rows[0]["reason"], "opening_balance")
        self.assertEqual(rows[0]["idempotency_key"], "opening-balance:321")
        connection.close()

    def test_receipt_indexes_are_created_when_legacy_data_is_clean(self):
        indexes = {
            row["name"] for row in self.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index'"
            )
        }
        self.assertIn("uq_manual_payments_receipt_file_id", indexes)
        self.assertIn("uq_manual_payments_receipt_unique_id", indexes)

    def test_empty_receipt_file_id_is_rejected(self):
        payment = create_topup(self.conn, 123, 5000)
        with self.assertRaises(ValueError):
            attach_receipt(self.conn, payment["payment_id"], 123, " ")

    def test_wallet_idempotency_key_cannot_be_reused_for_different_amount(self):
        post_wallet_entry(
            self.conn, 123, 8000, "credit", "test", "test", "1", "same-key"
        )
        with self.assertRaises(ValueError):
            post_wallet_entry(
                self.conn, 123, 9000, "credit", "test", "test", "2", "same-key"
            )

    def test_wallet_idempotency_key_cannot_be_reused_for_another_reference(self):
        post_wallet_entry(
            self.conn, 123, 8000, "credit", "test", "test", "reference-a", "same-reference-key"
        )
        with self.assertRaises(ValueError):
            post_wallet_entry(
                self.conn, 123, 8000, "credit", "test", "test", "reference-b", "same-reference-key"
            )

    def test_wallet_ledger_reconciliation_detects_snapshot_drift(self):
        from src.billing.wallet import wallet_reconciliation_report

        post_wallet_entry(
            self.conn, 123, 8000, "credit", "test", "test", "1", "credit:reconcile"
        )
        post_wallet_entry(
            self.conn, 123, 3000, "debit", "order", "order", "1", "debit:reconcile"
        )
        self.assertEqual(wallet_reconciliation_report(self.conn), [])
        self.conn.execute(
            "UPDATE users SET balance_uzs=balance_uzs+1 WHERE telegram_id=123"
        )
        report = wallet_reconciliation_report(self.conn)
        self.assertEqual(len(report), 1)
        self.assertEqual(report[0]["difference"], 1)
        self.assertEqual(report[0]["ledger_balance"], 5000)

    def test_debit_is_idempotent_and_prevents_negative_balance(self):
        post_wallet_entry(self.conn, 123, 8000, "credit", "test", "test", "1", "credit:test:1")
        balance = post_wallet_entry(self.conn, 123, 5000, "debit", "order", "order", "1", "debit:1")
        self.assertEqual(balance, 3000)
        self.assertEqual(
            post_wallet_entry(self.conn, 123, 5000, "debit", "order", "order", "1", "debit:1"),
            3000,
        )
        with self.assertRaises(ValueError):
            post_wallet_entry(self.conn, 123, 4000, "debit", "order", "order", "2", "debit:2")


if __name__ == "__main__":
    unittest.main()
