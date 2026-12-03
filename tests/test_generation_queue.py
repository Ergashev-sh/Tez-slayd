"""Durable generation queue tests on an isolated SQLite database."""
import json
import sqlite3
import time
import unittest

from src.jobs.queue import (
    claim_next_job,
    complete_job,
    enqueue_generation_job,
    ensure_generation_jobs,
    fail_job,
    mark_refund_done,
    pending_failed_jobs,
)


class GenerationQueueTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        ensure_generation_jobs(self.conn)
        self.now = time.time()

    def tearDown(self):
        self.conn.close()

    def test_job_is_claimed_and_completed_once(self):
        enqueue_generation_job(self.conn, 12, {"topic": "Test"})
        job = claim_next_job(self.conn, now=self.now + 1)
        self.assertEqual(job["order_id"], 12)
        self.assertEqual(job["attempt"], 1)
        self.assertIsNone(claim_next_job(self.conn, now=self.now + 2))
        complete_job(self.conn, job["id"])
        self.assertIsNone(claim_next_job(self.conn, now=self.now + 200))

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

    def test_abandoned_processing_job_is_recovered_after_lease(self):
        enqueue_generation_job(self.conn, 14, {"topic": "Recovery"})
        first = claim_next_job(self.conn, now=self.now + 1)
        recovered = claim_next_job(self.conn, now=self.now + 182)
        self.assertEqual(recovered["id"], first["id"])
        self.assertEqual(recovered["attempt"], 2)


if __name__ == "__main__":
    unittest.main()
