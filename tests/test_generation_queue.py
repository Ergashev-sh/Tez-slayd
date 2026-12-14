"""Durable generation queue tests on an isolated SQLite database."""
import json
import sqlite3
import time
import unittest

from src.jobs.queue import (
    claim_next_job,
    renew_lease,
    complete_job,
    enqueue_generation_job,
    ensure_generation_jobs,
    fail_job,
    mark_refund_done,
    pending_failed_jobs,
    queue_diagnostics,
    record_sqlite_busy,
    update_progress,
)


class GenerationQueueTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        ensure_generation_jobs(self.conn)
        self.now = time.time()

    def tearDown(self):
        self.conn.close()

    def test_legacy_generation_jobs_schema_gets_progress_migration(self):
        legacy = sqlite3.connect(":memory:")
        legacy.row_factory = sqlite3.Row
        legacy.execute(
            """CREATE TABLE generation_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL UNIQUE,
                payload TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                attempts INTEGER NOT NULL DEFAULT 0,
                next_run_at REAL NOT NULL DEFAULT 0,
                locked_at REAL,
                last_error TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        ensure_generation_jobs(legacy)
        columns = {row["name"] for row in legacy.execute("PRAGMA table_info(generation_jobs)")}
        self.assertTrue({"refund_done", "progress", "progress_stage"}.issubset(columns))
        legacy.close()

    def test_job_is_claimed_and_completed_once(self):
        enqueue_generation_job(self.conn, 12, {"topic": "Test"})
        job = claim_next_job(self.conn, now=self.now + 1)
        self.assertEqual(job["order_id"], 12)
        self.assertEqual(job["attempt"], 1)
        self.assertIsNone(claim_next_job(self.conn, now=self.now + 2))
        complete_job(self.conn, job["id"])
        completed = self.conn.execute(
            "SELECT status,progress,progress_stage FROM generation_jobs WHERE id=?", (job["id"],)
        ).fetchone()
        self.assertEqual((completed["status"], completed["progress"], completed["progress_stage"]),
                         ("completed", 100, "Yakunlandi"))
        self.assertIsNone(claim_next_job(self.conn, now=self.now + 200))

    def test_progress_is_monotonic_and_terminal_failure_preserves_last_value(self):
        enqueue_generation_job(self.conn, 31, {"topic": "Progress"})
        job = claim_next_job(self.conn, now=self.now + 1)
        self.assertTrue(update_progress(self.conn, job["id"], 45, "Matn yozilmoqda"))
        self.assertTrue(update_progress(self.conn, job["id"], 30, "Eski bosqich"))
        self.conn.execute("UPDATE generation_jobs SET attempts=3 WHERE id=?", (job["id"],))
        self.assertTrue(fail_job(self.conn, job["id"], 3, "PermanentError", now=self.now + 2))
        row = self.conn.execute(
            "SELECT status,progress,progress_stage FROM generation_jobs WHERE id=?", (job["id"],)
        ).fetchone()
        self.assertEqual((row["status"], row["progress"], row["progress_stage"]),
                         ("failed", 45, "Matn yozilmoqda"))

    def test_failed_job_retries_then_dead_letters(self):
        enqueue_generation_job(self.conn, 13, {"topic": "Retry"})
        first = claim_next_job(self.conn, now=self.now + 1)
        self.assertFalse(fail_job(self.conn, first["id"], 1, "TemporaryError", now=self.now + 1))
        self.assertIsNone(claim_next_job(self.conn, now=self.now + 5))
        second = claim_next_job(self.conn, now=self.now + 20)
        self.assertEqual(second["attempt"], 2)
        self.assertFalse(fail_job(self.conn, second["id"], 2, "TemporaryError", now=self.now + 20))
        third = claim_next_job(self.conn, now=self.now + 50)
        self.assertEqual(third["attempt"], 3)
        self.assertTrue(fail_job(self.conn, third["id"], 3, "PermanentError", now=self.now + 50))
        row = self.conn.execute(
            "SELECT status,last_error FROM generation_jobs WHERE order_id=13"
        ).fetchone()
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["last_error"], "PermanentError")
        self.assertEqual(pending_failed_jobs(self.conn), [{"id": third["id"], "order_id": 13}])
        mark_refund_done(self.conn, third["id"])
        self.assertEqual(pending_failed_jobs(self.conn), [])

    def test_terminal_failure_syncs_full_error_to_miniapp_order(self):
        self.conn.execute(
            """CREATE TABLE miniapp_orders (
                id INTEGER PRIMARY KEY, status TEXT, error_message TEXT, finished_at TEXT, updated_at TEXT
            )"""
        )
        self.conn.execute(
            "INSERT INTO miniapp_orders(id,status) VALUES(91,'processing')"
        )
        enqueue_generation_job(self.conn, 91, {"topic": "Sync"})
        job = claim_next_job(self.conn, now=self.now + 1)
        self.conn.execute(
            "UPDATE generation_jobs SET attempts=3 WHERE id=?", (job["id"],)
        )
        full_error = "RuntimeError: " + ("provider detail " * 40)
        self.assertTrue(fail_job(
            self.conn, job["id"], 3, full_error, now=self.now + 2
        ))
        order = self.conn.execute(
            "SELECT status,error_message,finished_at FROM miniapp_orders WHERE id=91"
        ).fetchone()
        self.assertEqual(order["status"], "failed")
        self.assertEqual(order["error_message"], full_error[:500])
        self.assertIsNotNone(order["finished_at"])
        queued = self.conn.execute(
            "SELECT last_error FROM generation_jobs WHERE id=?", (job["id"],)
        ).fetchone()
        self.assertEqual(queued["last_error"], full_error[:500])

    def test_abandoned_processing_job_is_recovered_after_lease(self):
        enqueue_generation_job(self.conn, 14, {"topic": "Recovery"})
        first = claim_next_job(self.conn, now=self.now + 1)
        recovered = claim_next_job(self.conn, now=self.now + 182)
        self.assertEqual(recovered["id"], first["id"])
        self.assertEqual(recovered["attempt"], 2)

    def test_stale_attempt_cannot_complete_or_fail_reclaimed_job(self):
        enqueue_generation_job(self.conn, 15, {"topic": "Fencing"})
        first = claim_next_job(self.conn, now=self.now + 1)
        second = claim_next_job(self.conn, now=self.now + 182)
        self.assertEqual(second["attempt"], 2)
        self.assertFalse(complete_job(self.conn, first["id"], first["attempt"]))
        self.assertIsNone(
            fail_job(self.conn, first["id"], first["attempt"], "LateError", now=self.now + 183)
        )
        row = self.conn.execute(
            "SELECT status,attempts FROM generation_jobs WHERE id=?", (first["id"],)
        ).fetchone()
        self.assertEqual((row["status"], row["attempts"]), ("processing", 2))
        self.assertTrue(renew_lease(self.conn, second["id"], second["attempt"], now=self.now + 200))
        self.assertTrue(complete_job(self.conn, second["id"], second["attempt"]))

    def test_queue_diagnostics_report_lease_status_retries_and_sqlite_contention(self):
        enqueue_generation_job(self.conn, 21, {"topic": "Telemetry fixture"})
        first = claim_next_job(self.conn, now=self.now + 1)
        active = queue_diagnostics(self.conn, now=self.now + 2)
        self.assertEqual(active["active_leases"], 1)
        self.assertEqual(active["statuses"]["processing"], 1)
        self.assertEqual(active["generation_retry_attempts"], 0)

        self.assertFalse(fail_job(self.conn, first["id"], first["attempt"], "TemporaryError", now=self.now + 2))
        second = claim_next_job(self.conn, now=self.now + 20)
        self.assertEqual(second["attempt"], 2)
        record_sqlite_busy(sqlite3.OperationalError("database is locked"))
        diagnostics = queue_diagnostics(self.conn, now=self.now + 21)
        self.assertEqual(diagnostics["generation_retry_attempts"], 1)
        self.assertGreaterEqual(diagnostics["sqlite_busy_events"], 1)
        self.assertEqual(diagnostics["lease_seconds"], 180)

    def test_generation_error_telemetry_omits_user_text_and_all_credentials(self):
        from webhook_app import _safe_generation_error

        secrets = (
            "AIzaSyExampleGeminiKey_12345678901234567890",
            "123456789:TelegramBotToken_abcdefghijklmnopqrstuvwxyz",
            "webhook-secret-value-should-never-appear",
            "BOT_TOKEN=telegram-secret",
            "GEMINI_API_KEY=gemini-secret",
            "WEBHOOK_SECRET=webhook-secret",
            "student's private presentation topic",
        )
        error = RuntimeError(" | ".join(secrets))
        safe = _safe_generation_error(error)
        self.assertTrue(safe.startswith("RuntimeError: "))
        self.assertLessEqual(len(safe), 500)

    def test_lease_renewal_rejects_wrong_attempt(self):
        enqueue_generation_job(self.conn, 16, {"topic": "Lease"})
        job = claim_next_job(self.conn, now=self.now + 1)
        self.assertFalse(renew_lease(self.conn, job["id"], job["attempt"] + 1, now=self.now + 100))
        self.assertTrue(renew_lease(self.conn, job["id"], job["attempt"], now=self.now + 100))


if __name__ == "__main__":
    unittest.main()
