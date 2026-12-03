"""Webhook runtime startup must be limited to trusted entrypoints."""

import unittest
from unittest.mock import patch

import webhook_app


class WebhookStartupGuardTests(unittest.TestCase):
    def setUp(self):
        self.client = webhook_app.app.test_client()
        self.secret = webhook_app.WEBHOOK_SECRET
        self.headers = {"X-Telegram-Bot-Api-Secret-Token": self.secret}

    def test_invalid_secret_does_not_start_runtime_or_enqueue_update(self):
        with (
            patch.object(webhook_app, "_ensure_runtime") as ensure,
            patch.object(webhook_app, "_enqueue_update") as enqueue,
        ):
            response = self.client.post(
                webhook_app.WEBHOOK_PATH,
                json={"update_id": 101},
                headers={"X-Telegram-Bot-Api-Secret-Token": "invalid"},
            )

        self.assertEqual(response.status_code, 403)
        ensure.assert_not_called()
        enqueue.assert_not_called()

    def test_invalid_payload_does_not_start_runtime(self):
        with patch.object(webhook_app, "_ensure_runtime") as ensure:
            response = self.client.post(
                webhook_app.WEBHOOK_PATH,
                json={"message": "missing update id"},
                headers=self.headers,
            )

        self.assertEqual(response.status_code, 400)
        ensure.assert_not_called()

    def test_valid_webhook_starts_runtime_before_durable_enqueue(self):
        with (
            patch.object(webhook_app, "_ensure_runtime", return_value=True) as ensure,
            patch.object(webhook_app, "_enqueue_update") as enqueue,
        ):
            response = self.client.post(
                webhook_app.WEBHOOK_PATH,
                json={"update_id": 102},
                headers=self.headers,
            )

        self.assertEqual(response.status_code, 200)
        ensure.assert_called_once_with()
        enqueue.assert_called_once_with(102, {"update_id": 102})

    def test_runtime_failure_returns_503_without_enqueue(self):
        with (
            patch.object(webhook_app, "_ensure_runtime", return_value=False),
            patch.object(webhook_app, "_enqueue_update") as enqueue,
        ):
            response = self.client.post(
                webhook_app.WEBHOOK_PATH,
                json={"update_id": 103},
                headers=self.headers,
            )

        self.assertEqual(response.status_code, 503)
        enqueue.assert_not_called()

    def test_health_is_an_explicit_runtime_entrypoint(self):
        with (
            patch.object(webhook_app, "_ensure_runtime", return_value=True) as ensure,
            patch.object(webhook_app, "_pending_count", return_value=0),
        ):
            response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        ensure.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
