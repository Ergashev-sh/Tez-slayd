"""Contract tests for the Flask Telegram webhook adapter."""

from concurrent.futures import Future
from contextlib import closing
from unittest import TestCase
from unittest.mock import Mock, patch

from src import webhook_app


class FakeWorker:
    def __init__(self, ready=True, alive=True):
        self.thread = Mock()
        self.thread.is_alive.return_value = alive
        self.ready = Future()
        if ready:
            self.ready.set_result(True)
        self.submit_update = Mock()


class WebhookQueueTests(TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        import bot

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db_path_patch = patch.object(bot, "DB_PATH", Path(self.temp.name) / "queue.sqlite3")
        self.db_path_patch.start()
        self.addCleanup(self.db_path_patch.stop)
        bot.init_db()
        webhook_app._initialize_update_queue()

    def test_duplicate_update_id_is_persisted_only_once(self):
        payload = {"update_id": 50, "message": {"message_id": 1}}
        self.assertTrue(webhook_app._enqueue_update(50, payload))
        self.assertFalse(webhook_app._enqueue_update(50, payload))
        from bot import get_db
        with get_db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM webhook_updates").fetchone()[0], 1)

    def test_updates_are_claimed_in_id_order(self):
        webhook_app._enqueue_update(102, {"update_id": 102})
        webhook_app._enqueue_update(101, {"update_id": 101})
        first = webhook_app._claim_next_update()
        second = webhook_app._claim_next_update()
        self.assertEqual(first["update_id"], 101)
        self.assertEqual(second["update_id"], 102)

    def test_cancelled_dispatch_releases_update_claim_immediately(self):
        import asyncio
        from unittest.mock import AsyncMock

        webhook_app._enqueue_update(78, {"update_id": 78})
        instance = object.__new__(webhook_app.TelegramWorker)
        instance.bot = object()
        instance.dispatcher = Mock()
        instance.dispatcher.feed_update = AsyncMock(side_effect=asyncio.CancelledError)

        with self.assertRaises(asyncio.CancelledError):
            asyncio.run(instance._drain_updates())

        from bot import get_db
        with get_db() as conn:
            row = conn.execute(
                "SELECT status, attempts, last_error FROM webhook_updates WHERE update_id=78"
            ).fetchone()
        self.assertEqual(row["status"], "pending")
        self.assertEqual(row["attempts"], 1)
        self.assertIn("qayta navbatga", row["last_error"])

    def test_dispatch_retries_when_processed_state_write_fails(self):
        import asyncio
        from unittest.mock import AsyncMock

        webhook_app._enqueue_update(79, {"update_id": 79})
        instance = object.__new__(webhook_app.TelegramWorker)
        instance.bot = object()
        instance.dispatcher = Mock()
        instance.dispatcher.feed_update = AsyncMock()
        mark_processed = webhook_app._mark_update_processed
        mark_calls = 0

        def fail_once_then_mark(update_id):
            nonlocal mark_calls
            mark_calls += 1
            if mark_calls == 1:
                raise RuntimeError("temporary SQLite write failure")
            return mark_processed(update_id)

        with patch.object(
            webhook_app,
            "_mark_update_processed",
            side_effect=fail_once_then_mark,
        ), patch.object(webhook_app.asyncio, "sleep", new=AsyncMock()):
            asyncio.run(instance._drain_updates())

        self.assertEqual(instance.dispatcher.feed_update.await_count, 2)
        from bot import get_db
        with get_db() as conn:
            row = conn.execute(
                "SELECT status, attempts, last_error FROM webhook_updates WHERE update_id=79"
            ).fetchone()
        self.assertEqual(row["status"], "processed")
        self.assertEqual(row["attempts"], 2)
        self.assertIsNone(row["last_error"])

    def test_failed_transition_does_not_overwrite_non_processing_state(self):
        webhook_app._enqueue_update(80, {"update_id": 80})
        webhook_app._claim_next_update()
        from bot import get_db
        with get_db() as conn:
            conn.execute(
                "UPDATE webhook_updates SET status='failed', last_error='admin decision' "
                "WHERE update_id=80"
            )
        webhook_app._fail_update_attempt(80, 1, "late handler error")
        with get_db() as conn:
            row = conn.execute(
                "SELECT status, last_error FROM webhook_updates WHERE update_id=80"
            ).fetchone()
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["last_error"], "admin decision")

    def test_processed_transition_does_not_overwrite_failed_state(self):
        webhook_app._enqueue_update(81, {"update_id": 81})
        webhook_app._claim_next_update()
        from bot import get_db
        with get_db() as conn:
            conn.execute(
                "UPDATE webhook_updates SET status='failed', last_error='manual stop' "
                "WHERE update_id=81"
            )
        webhook_app._mark_update_processed(81)
        with get_db() as conn:
            row = conn.execute(
                "SELECT status, last_error, processed_at FROM webhook_updates WHERE update_id=81"
            ).fetchone()
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["last_error"], "manual stop")
        self.assertIsNone(row["processed_at"])

    def test_interrupted_processing_update_returns_to_pending(self):
        webhook_app._enqueue_update(77, {"update_id": 77})
        webhook_app._claim_next_update()
        self.assertEqual(webhook_app._recover_interrupted_updates(), 1)
        claimed = webhook_app._claim_next_update()
        self.assertEqual(claimed["update_id"], 77)
        self.assertEqual(claimed["attempts"], 2)

    def test_failed_update_is_retried_then_marked_failed(self):
        webhook_app._enqueue_update(88, {"update_id": 88})
        for attempt in range(1, webhook_app.WEBHOOK_MAX_ATTEMPTS + 1):
            claimed = webhook_app._claim_next_update()
            self.assertEqual(claimed["attempts"], attempt)
            webhook_app._fail_update_attempt(88, attempt, "temporary failure")
        from bot import get_db
        with get_db() as conn:
            row = conn.execute("SELECT status,attempts,last_error FROM webhook_updates WHERE update_id=88").fetchone()
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["attempts"], webhook_app.WEBHOOK_MAX_ATTEMPTS)
        self.assertEqual(row["last_error"], "temporary failure")

    def test_concurrent_duplicate_enqueues_store_one_update(self):
        import threading
        barrier = threading.Barrier(2)
        results = []
        errors = []

        def enqueue():
            try:
                barrier.wait()
                results.append(webhook_app._enqueue_update(909, {"update_id": 909}))
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=enqueue) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        self.assertFalse(errors)
        self.assertEqual(sum(bool(value) for value in results), 1)
        from bot import get_db
        with get_db() as conn:
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM webhook_updates WHERE update_id=909"
            ).fetchone()[0], 1)

    def test_concurrent_claims_never_claim_the_same_update(self):
        import threading
        for update_id in range(1000, 1010):
            webhook_app._enqueue_update(update_id, {"update_id": update_id})
        barrier = threading.Barrier(2)
        claimed = []
        errors = []

        def claim_many():
            try:
                barrier.wait()
                while True:
                    row = webhook_app._claim_next_update()
                    if row is None:
                        return
                    claimed.append(row["update_id"])
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=claim_many) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        self.assertFalse(errors)
        self.assertEqual(sorted(claimed), list(range(1000, 1010)))
        self.assertEqual(len(claimed), len(set(claimed)))

    def test_concurrent_queue_limit_is_enforced(self):
        import threading
        barrier = threading.Barrier(2)
        outcomes = []
        with patch.object(webhook_app, "WEBHOOK_QUEUE_LIMIT", 1):
            def enqueue(update_id):
                try:
                    barrier.wait()
                    outcomes.append(webhook_app._enqueue_update(
                        update_id, {"update_id": update_id}
                    ))
                except OverflowError:
                    outcomes.append("full")
            threads = [threading.Thread(target=enqueue, args=(uid,)) for uid in (21, 22)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)
        self.assertEqual(outcomes.count(True), 1)
        self.assertEqual(outcomes.count("full"), 1)

    def test_queue_poll_loop_rechecks_pending_work(self):
        import asyncio
        from unittest.mock import Mock

        instance = object.__new__(webhook_app.TelegramWorker)
        instance._ensure_drain = Mock()
        sleeps = []

        async def stop_after_second_poll(seconds):
            sleeps.append(seconds)
            if len(sleeps) == 2:
                raise asyncio.CancelledError

        with patch.object(webhook_app.asyncio, "sleep", side_effect=stop_after_second_poll):
            with self.assertRaises(asyncio.CancelledError):
                asyncio.run(instance._poll_pending_updates())

        self.assertEqual(sleeps, [5, 5])
        self.assertEqual(instance._ensure_drain.call_count, 2)

    def test_queue_limit_rejects_new_update(self):
        with patch.object(webhook_app, "WEBHOOK_QUEUE_LIMIT", 1):
            webhook_app._enqueue_update(1, {"update_id": 1})
            with self.assertRaises(OverflowError):
                webhook_app._enqueue_update(2, {"update_id": 2})



class AdminDeliveryRetryTests(TestCase):
    def test_admin_retry_requeues_failed_and_pending_deliveries(self):
        from types import SimpleNamespace

        client = webhook_app.app.test_client()
        original_worker = webhook_app.worker
        loop = Mock()
        loop.is_running.return_value = True
        webhook_app.worker = SimpleNamespace(bot=object(), loop=loop)
        future = Mock()
        future.result.return_value = 4
        try:
            with patch.object(webhook_app, "_telegram_admin_id", return_value=123), \
                 patch.object(webhook_app, "requeue_failed_deliveries", return_value=3) as requeue, \
                 patch.object(webhook_app.asyncio, "run_coroutine_threadsafe", return_value=future):
                response = client.post("/api/admin/delivery/retry")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json(), {
                "ok": True, "requeued": 3, "delivered": 4,
            })
            requeue.assert_called_once_with(limit=100)
        finally:
            webhook_app.worker = original_worker


class WorkerShutdownTests(TestCase):
    def test_loop_closes_even_when_bot_session_close_fails(self):
        import asyncio
        from types import SimpleNamespace

        class BrokenSession:
            async def close(self):
                raise RuntimeError("close failed")

        loop = asyncio.new_event_loop()
        bot = SimpleNamespace(session=BrokenSession())
        webhook_app._shutdown_worker_loop(loop, bot)
        self.assertTrue(loop.is_closed())

    def test_shutdown_cancels_pending_tasks_before_closing_loop(self):
        import asyncio

        loop = asyncio.new_event_loop()
        started = []

        async def waiting_worker():
            started.append(True)
            await asyncio.Event().wait()

        task = loop.create_task(waiting_worker())
        loop.run_until_complete(asyncio.sleep(0))
        self.assertTrue(started)
        webhook_app._shutdown_worker_loop(loop, None)
        self.assertTrue(task.cancelled())
        self.assertTrue(loop.is_closed())


class WebhookHealthTests(TestCase):
    def setUp(self):
        self.client = webhook_app.app.test_client()
        self.original_worker = webhook_app.worker

    def tearDown(self):
        webhook_app.worker = self.original_worker

    def test_health_returns_503_when_worker_is_missing(self):
        webhook_app.worker = None
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["status"], "error")

    def test_health_returns_503_when_worker_thread_has_stopped(self):
        webhook_app.worker = FakeWorker(alive=False)
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["status"], "error")

    def test_health_returns_503_while_worker_is_starting(self):
        webhook_app.worker = FakeWorker(ready=False)
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["status"], "starting")

    def test_health_returns_503_when_startup_failed(self):
        worker = FakeWorker(ready=False)
        worker.ready.set_exception(RuntimeError("startup failed"))
        webhook_app.worker = worker
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["status"], "error")

    def test_health_returns_ok_when_worker_is_ready(self):
        webhook_app.worker = FakeWorker()
        with patch.object(webhook_app, "_get_update_queue_counts", return_value={"pending": 0, "processing": 0, "failed": 0}), \
             patch.object(webhook_app, "_get_delivery_queue_counts", return_value={"pending": 0, "sending": 0, "sent": 0, "failed": 0}):
            response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "ok")
        self.assertEqual(response.get_json()["queue"], {"pending": 0, "processing": 0, "failed": 0})
        self.assertEqual(response.get_json()["delivery"], {
            "pending": 0, "sending": 0, "sent": 0, "failed": 0,
        })

    def test_delivery_queue_counts_include_only_known_delivery_states(self):
        import tempfile
        from pathlib import Path
        import bot

        with tempfile.TemporaryDirectory() as temp:
            with patch.object(bot, "DB_PATH", Path(temp) / "delivery-health.sqlite3"):
                bot.init_db()
                from bot import get_db
                with get_db() as conn:
                    for state in ("pending", "sending", "sent", "failed", "not_required"):
                        conn.execute(
                            "INSERT INTO presentation_requests "
                            "(telegram_id, slide_count, template_code, template_name, topic, status, delivery_status) "
                            "VALUES (1, 10, 'standard', 'Standard', 'Test', 'completed', ?)",
                            (state,),
                        )
                counts = webhook_app._get_delivery_queue_counts()

        self.assertEqual(counts, {
            "pending": 1, "sending": 1, "sent": 1, "failed": 1,
        })

    def test_delivery_queue_counts_handle_legacy_schema(self):
        import tempfile
        import sqlite3
        from pathlib import Path
        import bot

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "legacy.sqlite3"
            with patch.object(bot, "DB_PATH", path):
                with closing(sqlite3.connect(path)) as conn, conn:
                    conn.execute(
                        "CREATE TABLE presentation_requests "
                        "(id INTEGER PRIMARY KEY, telegram_id INTEGER, status TEXT)"
                    )
                counts = webhook_app._get_delivery_queue_counts()

        self.assertEqual(counts, {
            "pending": 0, "sending": 0, "sent": 0, "failed": 0,
        })


class TelegramWebhookTests(TestCase):
    def setUp(self):
        self.client = webhook_app.app.test_client()
        self.original_worker = webhook_app.worker
        self.original_secret = webhook_app.WEBHOOK_SECRET
        webhook_app.WEBHOOK_SECRET = "test_secret_123"

    def tearDown(self):
        webhook_app.worker = self.original_worker
        webhook_app.WEBHOOK_SECRET = self.original_secret

    def post_update(self, payload, secret="test_secret_123"):
        return self.client.post(
            "/telegram/webhook",
            json=payload,
            headers={"X-Telegram-Bot-Api-Secret-Token": secret},
        )

    def test_rejects_request_without_worker(self):
        webhook_app.worker = None
        response = self.post_update({"update_id": 1})
        self.assertEqual(response.status_code, 503)

    def test_rejects_request_when_worker_thread_has_stopped(self):
        webhook_app.worker = FakeWorker(alive=False)
        response = self.post_update({"update_id": 1})
        self.assertEqual(response.status_code, 503)

    def test_rejects_invalid_secret(self):
        webhook_app.worker = FakeWorker()
        response = self.post_update({"update_id": 1}, secret="wrong")
        self.assertEqual(response.status_code, 403)

    def test_rejects_non_object_json(self):
        webhook_app.worker = FakeWorker()
        response = self.post_update(["not", "an", "object"])
        self.assertEqual(response.status_code, 400)

    def test_submits_valid_update_to_dispatcher(self):
        worker = FakeWorker()
        webhook_app.worker = worker
        payload = {"update_id": 42, "message": {"message_id": 7}}
        response = self.post_update(payload)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])
        worker.submit_update.assert_called_once_with(payload)

    def test_invalid_update_returns_400(self):
        worker = FakeWorker()
        worker.submit_update.side_effect = ValueError("invalid update")
        webhook_app.worker = worker
        response = self.post_update({"update_id": 42})
        self.assertEqual(response.status_code, 400)

    def test_dispatch_submission_failure_returns_503(self):
        worker = FakeWorker()
        worker.submit_update.side_effect = RuntimeError("loop unavailable")
        webhook_app.worker = worker
        response = self.post_update({"update_id": 42})
        self.assertEqual(response.status_code, 503)


class MiniAppAdminSessionTests(TestCase):
    def test_valid_launch_token_creates_session_for_following_admin_requests(self):
        import time
        import hmac
        import hashlib
        from types import SimpleNamespace

        user_id = 5181532333
        bot_token = "test-miniapp-bot-token"
        issued_at = int(time.time())
        message = f"{user_id}:{issued_at}"
        signature = hmac.new(
            bot_token.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        launch_token = f"{user_id}.{issued_at}.{signature}"
        client = webhook_app.app.test_client()

        with patch.object(
            webhook_app, "settings", SimpleNamespace(bot_token=bot_token)
        ), patch.object(webhook_app, "is_admin", return_value=True):
            first = client.get(
                "/api/admin/me",
                headers={"X-Telegram-Launch-Token": launch_token},
                base_url="https://localhost",
            )
            self.assertEqual(first.status_code, 200)
            self.assertTrue(first.get_json()["admin"])

            # The short-lived URL token is not needed again after session exchange.
            second = client.get("/api/admin/me", base_url="https://localhost")
            self.assertEqual(second.status_code, 200)
            self.assertTrue(second.get_json()["admin"])

    def test_admin_session_is_revoked_when_database_role_is_removed(self):
        import time
        import hmac
        import hashlib
        from types import SimpleNamespace

        user_id = 5181532333
        bot_token = "test-miniapp-bot-token"
        issued_at = int(time.time())
        message = f"{user_id}:{issued_at}"
        signature = hmac.new(
            bot_token.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        launch_token = f"{user_id}.{issued_at}.{signature}"
        client = webhook_app.app.test_client()

        with patch.object(
            webhook_app, "settings", SimpleNamespace(bot_token=bot_token)
        ), patch.object(webhook_app, "is_admin", return_value=True):
            first = client.get(
                "/api/admin/me",
                headers={"X-Telegram-Launch-Token": launch_token},
                base_url="https://localhost",
            )
            self.assertEqual(first.status_code, 200)

        with patch.object(webhook_app, "is_admin", return_value=False):
            revoked = client.get("/api/admin/me", base_url="https://localhost")
        self.assertEqual(revoked.status_code, 403)
