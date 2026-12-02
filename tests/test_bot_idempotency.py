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

    def test_get_db_closes_connection_after_context(self):
        manager = bot.get_db()
        with manager as conn:
            conn.execute("SELECT 1")
        with self.assertRaises(bot.sqlite3.ProgrammingError):
            conn.execute("SELECT 1")

    def test_get_db_rolls_back_when_context_fails(self):
        with self.assertRaises(RuntimeError):
            with bot.get_db() as conn:
                conn.execute(
                    "INSERT INTO presentation_requests "
                    "(telegram_id,slide_count,template_code,template_name,topic) "
                    "VALUES (999,10,'standard','Standart','rollback test')"
                )
                raise RuntimeError("force rollback")
        with bot.get_db() as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM presentation_requests WHERE telegram_id=999"
            ).fetchone()[0]
        self.assertEqual(count, 0)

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
    def test_failed_webhook_updates_can_be_requeued_with_attempts_reset(self):
        with bot.get_db() as conn:
            conn.execute("""CREATE TABLE webhook_updates (
                update_id INTEGER PRIMARY KEY, payload TEXT NOT NULL,
                status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                last_error TEXT, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )""")
            conn.execute(
                "INSERT INTO webhook_updates(update_id,payload,status,attempts,last_error) "
                "VALUES (1,'{}','failed',5,'old failure'),(2,'{}','processed',1,NULL)"
            )
        self.assertEqual(bot.retry_failed_webhook_updates(limit=10), 1)
        with bot.get_db() as conn:
            row = conn.execute(
                "SELECT status,attempts,last_error FROM webhook_updates WHERE update_id=1"
            ).fetchone()
            untouched = conn.execute(
                "SELECT status FROM webhook_updates WHERE update_id=2"
            ).fetchone()
        self.assertEqual(row["status"], "pending")
        self.assertEqual(row["attempts"], 0)
        self.assertIsNone(row["last_error"])
        self.assertEqual(untouched["status"], "processed")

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



class DeliveryRecoveryTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db_patch = patch.object(bot, "DB_PATH", Path(self.temp.name) / "delivery.sqlite3")
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)
        bot.init_db()
        with bot.get_db() as conn:
            cursor = conn.execute(
                """INSERT INTO presentation_requests
                (telegram_id,slide_count,template_code,template_name,topic,status,delivery_status)
                VALUES (818,10,'standard','Standart','Yetkazish testi','completed','pending')"""
            )
            self.request_id = cursor.lastrowid
            from storage import save_archived_file
            save_archived_file(conn, 818, self.request_id, "presentation", "file-delivery", "caption")

    def test_startup_recovers_stuck_sending_delivery(self):
        with bot.get_db() as conn:
            conn.execute("UPDATE presentation_requests SET delivery_status='sending' WHERE id=?", (self.request_id,))
        bot.init_db()
        with bot.get_db() as conn:
            row = conn.execute("SELECT delivery_status FROM presentation_requests WHERE id=?", (self.request_id,)).fetchone()
        self.assertEqual(row["delivery_status"], "pending")

    def test_startup_does_not_reset_fresh_sending_delivery(self):
        with bot.get_db() as conn:
            conn.execute(
                "UPDATE presentation_requests SET delivery_status='sending', "
                "delivery_updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (self.request_id,),
            )
        bot.init_db()
        with bot.get_db() as conn:
            row = conn.execute(
                "SELECT delivery_status FROM presentation_requests WHERE id=?",
                (self.request_id,),
            ).fetchone()
        self.assertEqual(row["delivery_status"], "sending")

    def test_startup_recovers_only_stale_sending_delivery(self):
        with bot.get_db() as conn:
            conn.execute(
                "UPDATE presentation_requests SET delivery_status='sending', "
                "delivery_updated_at=datetime('now','-11 minutes') WHERE id=?",
                (self.request_id,),
            )
        bot.init_db()
        with bot.get_db() as conn:
            row = conn.execute(
                "SELECT delivery_status FROM presentation_requests WHERE id=?",
                (self.request_id,),
            ).fetchone()
        self.assertEqual(row["delivery_status"], "pending")

    def test_successful_delivery_marks_sent(self):
        class FakeBot:
            async def send_document(self, *args, **kwargs):
                return object()
        import asyncio
        result = asyncio.run(bot.deliver_archived_presentation(
            FakeBot(), self.request_id, 818, "file-delivery", "caption"
        ))
        self.assertTrue(result)
        with bot.get_db() as conn:
            row = conn.execute(
                "SELECT delivery_status, delivery_attempts, delivery_last_error FROM presentation_requests WHERE id=?",
                (self.request_id,),
            ).fetchone()
        self.assertEqual(row["delivery_status"], "sent")
        self.assertEqual(row["delivery_attempts"], 1)
        self.assertIsNone(row["delivery_last_error"])

    def test_cancelled_delivery_releases_claim_for_immediate_retry(self):
        class CancelledBot:
            async def send_document(self, *args, **kwargs):
                raise asyncio.CancelledError

        import asyncio
        with self.assertRaises(asyncio.CancelledError):
            asyncio.run(bot.deliver_archived_presentation(
                CancelledBot(), self.request_id, 818, "file-delivery", "caption"
            ))
        with bot.get_db() as conn:
            row = conn.execute(
                "SELECT delivery_status, delivery_attempts, delivery_last_error "
                "FROM presentation_requests WHERE id=?",
                (self.request_id,),
            ).fetchone()
        self.assertEqual(row["delivery_status"], "pending")
        self.assertEqual(row["delivery_attempts"], 1)
        self.assertIn("qayta uriniladi", row["delivery_last_error"])

    def test_failed_delivery_remains_retryable(self):
        class FailingBot:
            async def send_document(self, *args, **kwargs):
                raise RuntimeError("Telegram unavailable")
        import asyncio
        result = asyncio.run(bot.deliver_archived_presentation(
            FailingBot(), self.request_id, 818, "file-delivery", "caption", attempts=2
        ))
        self.assertFalse(result)
        with bot.get_db() as conn:
            row = conn.execute(
                "SELECT delivery_status, delivery_attempts, delivery_last_error FROM presentation_requests WHERE id=?",
                (self.request_id,),
            ).fetchone()
        self.assertEqual(row["delivery_status"], "pending")
        self.assertEqual(row["delivery_attempts"], 2)
        self.assertIn("Telegram unavailable", row["delivery_last_error"])

    def test_delivery_is_terminally_failed_after_ten_attempts(self):
        class FailingBot:
            async def send_document(self, *args, **kwargs):
                raise RuntimeError("permanent Telegram failure")
        import asyncio
        with bot.get_db() as conn:
            conn.execute(
                "UPDATE presentation_requests SET delivery_attempts=9 WHERE id=?",
                (self.request_id,),
            )
        result = asyncio.run(bot.deliver_archived_presentation(
            FailingBot(), self.request_id, 818, "file-delivery", "caption"
        ))
        self.assertFalse(result)
        with bot.get_db() as conn:
            row = conn.execute(
                "SELECT delivery_status, delivery_attempts FROM presentation_requests WHERE id=?",
                (self.request_id,),
            ).fetchone()
        self.assertEqual(row["delivery_status"], "failed")
        self.assertEqual(row["delivery_attempts"], 10)

    def test_admin_retry_requeues_terminal_delivery_failures(self):
        with bot.get_db() as conn:
            conn.execute(
                "UPDATE presentation_requests SET delivery_status='failed', "
                "delivery_attempts=10, delivery_last_error='old error' WHERE id=?",
                (self.request_id,),
            )
        self.assertEqual(bot.requeue_failed_deliveries(limit=10), 1)
        with bot.get_db() as conn:
            row = conn.execute(
                "SELECT delivery_status, delivery_attempts, delivery_last_error "
                "FROM presentation_requests WHERE id=?",
                (self.request_id,),
            ).fetchone()
        self.assertEqual(row["delivery_status"], "pending")
        self.assertEqual(row["delivery_attempts"], 0)
        self.assertIsNone(row["delivery_last_error"])

    def test_runtime_delivery_loop_retries_pending_batch(self):
        import asyncio

        calls = []

        async def fake_sleep(seconds):
            calls.append(("sleep", seconds))
            if sum(1 for kind, _ in calls if kind == "sleep") == 2:
                raise asyncio.CancelledError

        async def fake_retry(fake_bot):
            calls.append(("retry", fake_bot))
            return 1

        with patch.object(bot.asyncio, "sleep", side_effect=fake_sleep), patch.object(
            bot, "retry_pending_deliveries", side_effect=fake_retry
        ):
            with self.assertRaises(asyncio.CancelledError):
                asyncio.run(bot.delivery_retry_loop(object(), interval_seconds=30))

        self.assertEqual([kind for kind, _ in calls], ["sleep", "retry", "sleep"])
        self.assertEqual(calls[0][1], 30)



class BillingRecoveryTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db_patch = patch.object(bot, "DB_PATH", Path(self.temp.name) / "billing.sqlite3")
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)
        bot.init_db()
        from src.webhook_app import _ensure_miniapp_schema
        _ensure_miniapp_schema()

    def _add_user(self, telegram_id, balance=0, free_trial_eligible=0):
        with bot.get_db() as conn:
            conn.execute(
                "INSERT INTO users(telegram_id,balance_uzs,free_trial_eligible,free_trial_used) "
                "VALUES (?,?,?,0)",
                (telegram_id, balance, free_trial_eligible),
            )

    def _create_order(self, telegram_id):
        with bot.get_db() as conn:
            return bot.create_request_if_idle(
                conn, telegram_id=telegram_id, username=None, slide_count=10,
                template_code="academic", template_name="Akademik",
                topic="Billing recovery test", author=None,
            )


    def test_subscription_max_slide_limit_is_enforced_server_side(self):
        self._add_user(9004, balance=10000)
        with bot.get_db() as conn:
            conn.execute(
                "UPDATE miniapp_subscription_plans SET max_slides=15 WHERE id='standard'"
            )
            conn.execute(
                "INSERT INTO miniapp_subscriptions(telegram_id,plan_id,started_at,expires_at,presentation_limit,used_count,status) "
                "VALUES (9004,'standard',date('now'),date('now','+30 days'),10,0,'active')"
            )
        with bot.get_db() as conn:
            rejected = bot.create_request_if_idle(
                conn, telegram_id=9004, username=None, slide_count=20,
                template_code="academic", template_name="Akademik",
                topic="Too many slides", author=None,
            )
        self.assertEqual(rejected, -4)
        with bot.get_db() as conn:
            self.assertEqual(
                conn.execute("SELECT balance_uzs FROM users WHERE telegram_id=9004").fetchone()[0],
                10000,
            )
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM presentation_requests WHERE telegram_id=9004").fetchone()[0],
                0,
            )
        with bot.get_db() as conn:
            allowed = bot.create_request_if_idle(
                conn, telegram_id=9004, username=None, slide_count=15,
                template_code="academic", template_name="Akademik",
                topic="Allowed slides", author=None,
            )
            used = conn.execute(
                "SELECT used_count FROM miniapp_subscriptions WHERE telegram_id=9004"
            ).fetchone()[0]
        self.assertIsNotNone(allowed)
        self.assertEqual(used, 1)

    def test_restart_recovery_refunds_paid_order_exactly_once(self):
        self._add_user(9001, balance=10000)
        request_id = self._create_order(9001)
        self.assertIsNotNone(request_id)
        with bot.get_db() as conn:
            self.assertEqual(
                conn.execute("SELECT balance_uzs FROM users WHERE telegram_id=9001").fetchone()[0],
                6000,
            )

        self.assertEqual(bot.recover_interrupted_requests(), 1)
        with bot.get_db() as conn:
            user = conn.execute(
                "SELECT balance_uzs FROM users WHERE telegram_id=9001"
            ).fetchone()
            order = conn.execute(
                "SELECT status,refund_processed FROM presentation_requests WHERE id=?",
                (request_id,),
            ).fetchone()
        self.assertEqual(user["balance_uzs"], 10000)
        self.assertEqual(order["status"], "failed")
        self.assertEqual(order["refund_processed"], 1)

        self.assertEqual(bot.recover_interrupted_requests(), 0)
        with bot.get_db() as conn:
            balance = conn.execute(
                "SELECT balance_uzs FROM users WHERE telegram_id=9001"
            ).fetchone()[0]
        self.assertEqual(balance, 10000)

    def test_restart_recovery_restores_failed_free_trial(self):
        self._add_user(9002, free_trial_eligible=1)
        request_id = self._create_order(9002)
        self.assertIsNotNone(request_id)
        with bot.get_db() as conn:
            used = conn.execute(
                "SELECT free_trial_used FROM users WHERE telegram_id=9002"
            ).fetchone()[0]
        self.assertEqual(used, 1)

        bot.recover_interrupted_requests()
        with bot.get_db() as conn:
            user = conn.execute(
                "SELECT free_trial_used FROM users WHERE telegram_id=9002"
            ).fetchone()
            order = conn.execute(
                "SELECT free_trial_used,refund_processed FROM presentation_requests WHERE id=?",
                (request_id,),
            ).fetchone()
        self.assertEqual(user["free_trial_used"], 0)
        self.assertEqual(order["free_trial_used"], 1)
        self.assertEqual(order["refund_processed"], 1)

        retry_id = self._create_order(9002)
        self.assertIsNotNone(retry_id)
        with bot.get_db() as conn:
            used_after_retry = conn.execute(
                "SELECT free_trial_used FROM users WHERE telegram_id=9002"
            ).fetchone()[0]
        self.assertEqual(used_after_retry, 1)

    def test_recovered_order_notifies_user_with_retry_button(self):
        self._add_user(9003, balance=10000)
        request_id = self._create_order(9003)
        bot.recover_interrupted_requests()

        class FakeBot:
            def __init__(self):
                self.sent = []
            async def send_message(self, **kwargs):
                self.sent.append(kwargs)

        import asyncio
        fake = FakeBot()
        self.assertEqual(asyncio.run(bot.notify_recovered_requests(fake)), 1)
        self.assertEqual(fake.sent[0]["chat_id"], 9003)
        self.assertIn("qayta", fake.sent[0]["text"].casefold())
        self.assertEqual(
            fake.sent[0]["reply_markup"].inline_keyboard[0][0].callback_data,
            f"retry_order:{request_id}",
        )
        self.assertEqual(asyncio.run(bot.notify_recovered_requests(fake)), 0)
