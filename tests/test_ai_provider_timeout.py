"""Regression tests for bounded Gemini transport timeouts."""
import unittest
from unittest.mock import patch

from src.ai.provider import GeminiProvider


class GeminiProviderTimeoutTests(unittest.TestCase):
    def test_timeout_is_validated(self):
        for value in (9, 301, True, 90.0):
            with self.subTest(value=value), self.assertRaises(ValueError):
                GeminiProvider(api_key="key", model="test-model", timeout_seconds=value)

    @patch("src.ai.provider.genai.Client")
    def test_timeout_is_passed_to_google_transport_in_milliseconds(self, client_factory):
        GeminiProvider(api_key=" key ", model=" model ", timeout_seconds=75)
        client_factory.assert_called_once()
        kwargs = client_factory.call_args.kwargs
        self.assertEqual(kwargs["api_key"], "key")
        self.assertEqual(kwargs["http_options"].timeout, 75000)

    def test_injected_client_keeps_timeout_setting_without_network_client(self):
        class FakeClient:
            pass
        provider = GeminiProvider(
            api_key="", model="test-model", timeout_seconds=45, client=FakeClient()
        )
        self.assertEqual(provider.timeout_seconds, 45)


if __name__ == "__main__":
    unittest.main()
