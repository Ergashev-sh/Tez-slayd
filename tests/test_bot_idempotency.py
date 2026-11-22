"""Concurrency and idempotency regression tests for presentation requests."""

import tempfile
import threading
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import bot


class PresentationRequestIdempotencyTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db_patch = patch.object(bot, "DB_PATH", Path(self.temp.name) / "requests.sqlite3")
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)
        bot.init_db()

    def create(self, user_id=123):
        with bot.get_db() as conn:
            return bot.create_request_if_idle(
                conn, telegram_id=user_id, username=None, slide_count=10,
                template_code="standard", template_name="Standart",
                topic="Test mavzu", author=None,
            )

    def test_second_active_order_for_same_user_is_rejected(self):
        first = self.create()
        second = self.create()
        self.assertIsNotNone(first)
        self.assertIsNone(second)

    def test_different_users_can_create_orders_concurrently(self):
        results = []
        errors = []
        barrier = threading.Barrier(2)

        def worker(user_id):
            try:
                barrier.wait()
                results.append(self.create(user_id))
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(uid,)) for uid in (101, 202)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)

        self.assertFalse(errors)
        self.assertEqual(len(results), 2)
        self.assertTrue(all(results))

    def test_same_user_concurrent_submissions_create_only_one_order(self):
        results = []
        errors = []
        barrier = threading.Barrier(2)

        def worker():
            try:
                barrier.wait()
                results.append(self.create(303))
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)

        self.assertFalse(errors)
        self.assertEqual(sum(value is not None for value in results), 1)

    def test_failed_or_completed_orders_do_not_block_new_order(self):
        first = self.create(404)
        with bot.get_db() as conn:
            conn.execute("UPDATE presentation_requests SET status='completed' WHERE id=?", (first,))
        self.assertIsNotNone(self.create(404))


    def test_archived_presentation_is_reused_instead_of_duplicated(self):
        from storage import get_archived_presentation, save_archived_file
        with bot.get_db() as conn:
            first = save_archived_file(conn, 515, 77, "presentation", "file-A", "caption")
            second = save_archived_file(conn, 515, 77, "presentation", "file-B", "caption")
            row = get_archived_presentation(conn, 77)
        self.assertEqual(first, ("file-A", True))
        self.assertEqual(second, ("file-A", False))
        self.assertEqual(row["telegram_file_id"], "file-A")
        with bot.get_db() as conn:
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM archived_files WHERE request_id=77 AND file_type='presentation'"
            ).fetchone()[0], 1)

    def test_failed_transition_is_blocked_when_archive_exists(self):
        from storage import save_archived_file
        with bot.get_db() as conn:
            save_archived_file(conn, 616, 88, "presentation", "file-C", "caption")
            changed = bot.mark_request_failed(conn, 88, 1.2, RuntimeError("late error"))
        self.assertFalse(changed)

    def test_restart_recovery_keeps_archived_order_completed(self):
        from storage import save_archived_file
        with bot.get_db() as conn:
            cursor = conn.execute(
                """INSERT INTO presentation_requests
                (telegram_id,slide_count,template_code,template_name,topic,status)
                VALUES (717,10,'standard','Standart','Arxivli mavzu','processing')"""
            )
            request_id = cursor.lastrowid
            save_archived_file(conn, 717, request_id, "presentation", "file-D", "caption")
        bot.recover_interrupted_requests()
        with bot.get_db() as conn:
            row = conn.execute(
                "SELECT status FROM presentation_requests WHERE id=?", (request_id,)
            ).fetchone()
        self.assertEqual(row["status"], "completed")
    def test_webhook_monitor_returns_empty_when_table_is_missing(self):
        with bot.get_db() as conn:
            counts, latest = bot.get_webhook_queue_monitor(conn)
        self.assertEqual(counts, {"pending": 0, "processing": 0, "failed": 0})
        self.assertIsNone(latest)

    def test_webhook_monitor_includes_latest_failure(self):
        with bot.get_db() as conn:
            conn.execute("""CREATE TABLE webhook_updates (
                update_id INTEGER PRIMARY KEY, payload TEXT NOT NULL,
                status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                last_error TEXT, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )""")
            conn.execute(
                "INSERT INTO webhook_updates(update_id,payload,status,last_error) VALUES (1,'{}','failed','bad update')")
            counts, latest = bot.get_webhook_queue_monitor(conn)
        self.assertEqual(counts["failed"], 1)
        self.assertEqual(latest["update_id"], 1)
        self.assertEqual(latest["last_error"], "bad update")
