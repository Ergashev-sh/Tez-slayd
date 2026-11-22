"""Smoke tests for the SQLite user repository."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.database import db


class DatabaseTests(unittest.TestCase):
    def test_user_is_created_and_updated(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.sqlite3"
            with patch.object(
                db.settings.__class__,
                "resolved_database_path",
                lambda _self: database,
            ):
                db.init_db()
                db.upsert_user(12345, "student", "Test", "User")
                self.assertEqual(db.count_users(), 1)
                db.upsert_user(12345, "student_new", "Updated", "Name")
                self.assertEqual(db.count_users(), 1)


if __name__ == "__main__":
    unittest.main()
