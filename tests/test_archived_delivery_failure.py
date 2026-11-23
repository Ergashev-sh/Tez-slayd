import sqlite3
import unittest

from bot import mark_request_failed


class ArchivedDeliveryFailureTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.execute(
            "CREATE TABLE presentation_requests ("
            "id INTEGER PRIMARY KEY, status TEXT, finished_at TEXT, "
            "duration_seconds REAL, error_message TEXT)"
        )
        self.connection.execute(
            "INSERT INTO presentation_requests (id, status) VALUES (1, 'processing')"
        )

    def tearDown(self):
        self.connection.close()

    def test_failure_before_archive_marks_request_failed(self):
        changed = mark_request_failed(
            self.connection, 1, 12.5, RuntimeError("generation failed")
        )
        row = self.connection.execute(
            "SELECT status, duration_seconds, error_message FROM presentation_requests WHERE id=1"
        ).fetchone()
        self.assertTrue(changed)
        self.assertEqual(row, ("failed", 12.5, "generation failed"))

    def test_delivery_failure_after_archive_keeps_request_completed(self):
        self.connection.execute(
            "UPDATE presentation_requests SET status='completed' WHERE id=1"
        )
        changed = mark_request_failed(
            self.connection, 1, 18.0, RuntimeError("Telegram send failed"),
            archived_file_id="telegram-file-id",
        )
        status = self.connection.execute(
            "SELECT status FROM presentation_requests WHERE id=1"
        ).fetchone()[0]
        self.assertFalse(changed)
        self.assertEqual(status, "completed")


if __name__ == "__main__":
    unittest.main()
