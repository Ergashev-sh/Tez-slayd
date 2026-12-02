"""Focused tests for the production webhook HTTP boundary."""
from __future__ import annotations

import unittest
from unittest.mock import patch

from webhook_app import WEBHOOK_PATH, WEBHOOK_SECRET, app


class WebhookEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = app.test_client()
        self.runtime_patcher = patch("webhook_app._ensure_runtime", return_value=True)
        self.runtime_patcher.start()
        self.addCleanup(self.runtime_patcher.stop)

    def test_rejects_wrong_secret(self) -> None:
        response = self.client.post(
            WEBHOOK_PATH,
            json={"update_id": 123, "message": {}},
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong-secret"},
        )
        self.assertEqual(response.status_code, 403)

    @patch("webhook_app._enqueue_update")
    def test_persists_authorized_update_before_ack(self, enqueue) -> None:
        payload = {"update_id": 456, "message": {"message_id": 1}}
        response = self.client.post(
            WEBHOOK_PATH,
            json=payload,
            headers={"X-Telegram-Bot-Api-Secret-Token": WEBHOOK_SECRET},
        )
        self.assertEqual(response.status_code, 200)
        enqueue.assert_called_once_with(456, payload)

    def test_rejects_non_json_body(self) -> None:
        response = self.client.post(
            WEBHOOK_PATH,
            data="not-json",
            content_type="text/plain",
            headers={"X-Telegram-Bot-Api-Secret-Token": WEBHOOK_SECRET},
        )
        self.assertEqual(response.status_code, 415)

    def test_rejects_payload_without_update_id(self) -> None:
        response = self.client.post(
            WEBHOOK_PATH,
            json={"message": {"message_id": 1}},
            headers={"X-Telegram-Bot-Api-Secret-Token": WEBHOOK_SECRET},
        )
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
