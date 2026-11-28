"""Database tests for safe wallet and manual top-up operations."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.database import db


class DatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = Path(self.temp_dir.name) / "test.sqlite3"
        self.path_patch = patch.object(
            db.settings.__class__,
            "resolved_database_path",
            lambda _self: self.database,
        )
        self.path_patch.start()
        db.init_db()

    def tearDown(self) -> None:
        self.path_patch.stop()
        self.temp_dir.cleanup()

    def _user(self, telegram_id: int = 12345) -> None:
        db.upsert_user(telegram_id, "student", "Test", "User")

    def test_existing_user_and_wallet_are_preserved_on_reinit(self) -> None:
        self._user()
        self.assertEqual(db.get_balance(12345), 0)
        db.admin_adjust_balance(12345, 5000, 999, "test credit")
        db.init_db()
        self.assertEqual(db.count_users(), 1)
        self.assertEqual(db.get_balance(12345), 5000)

    def test_topup_approval_credits_once_and_records_transaction(self) -> None:
        self._user()
        request_id = db.create_topup_request(12345, 7000, "telegram-file-1")
        result = db.review_topup_request(request_id, 999, approve=True)
        self.assertEqual(result["status"], "approved")
        self.assertEqual(result["balance_after_uzs"], 7000)
        self.assertEqual(db.get_balance(12345), 7000)
        self.assertEqual(len(db.get_balance_transactions(12345)), 1)
        with self.assertRaises(ValueError):
            db.review_topup_request(request_id, 999, approve=True)
        self.assertEqual(db.get_balance(12345), 7000)

    def test_rejected_topup_does_not_change_balance(self) -> None:
        self._user()
        request_id = db.create_topup_request(12345, 4000, "telegram-file-2")
        result = db.review_topup_request(request_id, 999, approve=False)
        self.assertEqual(result["status"], "rejected")
        self.assertIsNone(result["balance_after_uzs"])
        self.assertEqual(db.get_balance(12345), 0)
        self.assertEqual(db.get_balance_transactions(12345), [])

    def test_admin_cannot_make_balance_negative(self) -> None:
        self._user()
        with self.assertRaises(ValueError):
            db.admin_adjust_balance(12345, -1000, 999, "invalid deduction")
        self.assertEqual(db.get_balance(12345), 0)

    def test_receipt_file_cannot_be_submitted_twice(self) -> None:
        self._user()
        db.create_topup_request(12345, 3000, "same-file")
        with self.assertRaises(Exception):
            db.create_topup_request(12345, 3000, "same-file")

    def test_user_upsert_does_not_reset_balance(self) -> None:
        self._user()
        db.admin_adjust_balance(12345, 2500, 999, "test credit")
        db.upsert_user(12345, "new_username", "Updated", "Name")
        self.assertEqual(db.get_balance(12345), 2500)


if __name__ == "__main__":
    unittest.main()
