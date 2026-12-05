"""Deterministic tests for the provider-neutral Gemini adapter."""
import unittest
from types import SimpleNamespace

from src.ai.provider import AIProvider, GeminiProvider


class FakeModels:
    def __init__(self, response=None, error=None):
        self.response = response or SimpleNamespace(text='{"ok": true}')
        self.error = error
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response


class FakeClient:
    def __init__(self, models):
        self.models = models


class GeminiProviderTests(unittest.IsolatedAsyncioTestCase):
    async def test_adapter_implements_provider_protocol_and_returns_json_text(self):
        models = FakeModels()
        provider = GeminiProvider(api_key="", model="test-model", client=FakeClient(models))
        self.assertIsInstance(provider, AIProvider)
        result = await provider.generate_json("prompt", max_output_tokens=8192)
        self.assertEqual(result, '{"ok": true}')
        self.assertEqual(models.calls[0]["model"], "test-model")
        self.assertEqual(models.calls[0]["contents"], "prompt")
        self.assertEqual(
            models.calls[0]["config"].response_mime_type,
            "application/json",
        )
        self.assertEqual(models.calls[0]["config"].max_output_tokens, 8192)

    async def test_rejects_empty_prompt(self):
        provider = GeminiProvider(api_key="", model="test-model", client=FakeClient(FakeModels()))
        with self.assertRaisesRegex(ValueError, "prompt bo'sh"):
            await provider.generate_json("  ", max_output_tokens=8192)

    async def test_rejects_out_of_range_output_limit(self):
        provider = GeminiProvider(api_key="", model="test-model", client=FakeClient(FakeModels()))
        with self.assertRaisesRegex(ValueError, "1024–32768"):
            await provider.generate_json("prompt", max_output_tokens=500)

    async def test_rejects_missing_api_key_without_injected_client(self):
        with self.assertRaisesRegex(ValueError, "GEMINI_API_KEY"):
            GeminiProvider(api_key="", model="test-model")

    async def test_rejects_empty_model(self):
        with self.assertRaisesRegex(ValueError, "GEMINI_MODEL"):
            GeminiProvider(api_key="key", model=" ")

    async def test_rejects_empty_provider_response(self):
        provider = GeminiProvider(
            api_key="",
            model="test-model",
            client=FakeClient(FakeModels(response=SimpleNamespace(text=None))),
        )
        with self.assertRaisesRegex(ValueError, "JSON javob"):
            await provider.generate_json("prompt", max_output_tokens=8192)

    async def test_provider_errors_propagate_for_bounded_retry_policy(self):
        provider = GeminiProvider(
            api_key="",
            model="test-model",
            client=FakeClient(FakeModels(error=RuntimeError("503 unavailable"))),
        )
        with self.assertRaisesRegex(RuntimeError, "503 unavailable"):
            await provider.generate_json("prompt", max_output_tokens=8192)


if __name__ == "__main__":
    unittest.main()
