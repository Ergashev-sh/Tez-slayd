"""Contract tests for the Flask Telegram webhook adapter."""

from concurrent.futures import Future
from unittest import TestCase
from unittest.mock import Mock

from src import webhook_app


class FakeWorker:
    def __init__(self, ready=True, alive=True):
        self.thread = Mock()
        self.thread.is_alive.return_value = alive
        self.ready = Future()
        if ready:
            self.ready.set_result(True)
        self.submit_update = Mock()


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
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "ok")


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
