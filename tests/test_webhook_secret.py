"""WEBHOOK_SECRET must prefer an independent, rotatable value over the
BOT_TOKEN-derived fallback."""
import dataclasses
import hashlib
import unittest
from unittest.mock import patch

import webhook_app


class WebhookSecretResolutionTests(unittest.TestCase):
    def test_uses_configured_secret_when_present(self):
        custom = dataclasses.replace(
            webhook_app.main_bot.settings, webhook_secret="my-rotatable-secret"
        )
        with patch.object(webhook_app.main_bot, "settings", custom):
            self.assertEqual(webhook_app._resolve_webhook_secret(), "my-rotatable-secret")

    def test_falls_back_to_bot_token_derived_value_when_unset(self):
        custom = dataclasses.replace(
            webhook_app.main_bot.settings, webhook_secret="", bot_token="dummy-token"
        )
        with patch.object(webhook_app.main_bot, "settings", custom):
            expected = hashlib.sha256(
                "tez-slayd-webhook-v1:dummy-token".encode("utf-8")
            ).hexdigest()
            self.assertEqual(webhook_app._resolve_webhook_secret(), expected)


if __name__ == "__main__":
    unittest.main()
