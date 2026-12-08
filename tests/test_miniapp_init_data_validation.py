"""Regression tests for Telegram Mini App initData HMAC validation."""

import hashlib
import hmac
import json
import time
import unittest
from types import SimpleNamespace
from urllib.parse import urlencode
from unittest.mock import patch

import miniapp_routes


class MiniAppInitDataValidationTests(unittest.TestCase):
    def test_hmac_includes_optional_signature_field(self) -> None:
        token = "123456789:TEST_TOKEN_FOR_UNIT_TESTS"
        auth_date = int(time.time())
        fields = {
            "auth_date": str(auth_date),
            "query_id": "AAExampleQueryId",
            "signature": "base64url-ed25519-signature",
            "user": json.dumps(
                {"id": 123456789, "first_name": "Test"},
                separators=(",", ":"),
            ),
        }
        data_check_string = "\n".join(
            f"{key}={value}" for key, value in sorted(fields.items())
        )
        secret_key = hmac.new(
            b"WebAppData", token.encode("utf-8"), hashlib.sha256
        ).digest()
        fields["hash"] = hmac.new(
            secret_key, data_check_string.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        raw = urlencode(fields)

        with (
            patch.object(
                miniapp_routes.main_bot,
                "settings",
                SimpleNamespace(bot_token=token),
            ),
            patch.object(miniapp_routes.time, "time", return_value=auth_date),
        ):
            result = miniapp_routes._verify_init_data(raw)

        self.assertEqual(result["user"]["id"], 123456789)


if __name__ == "__main__":
    unittest.main()
