"""Deterministic tests for Gemini provider configuration and retry behavior."""
import os
import unittest
from unittest.mock import patch

from src.ai.provider import (
    AIProviderError,
    AIProviderTimeout,
    AIRateLimitError,
    AIResponseError,
    GeminiConfig,
    GeminiProvider,
)


class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeApiError(Exception):
    def __init__(self, status_code, message="provider error"):
        super().__init__(message)
        self.status_code = status_code


class FakeModels:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return FakeResponse(outcome)


class FakeClient:
    def __init__(self, outcomes):
        self.models = FakeModels(outcomes)


def config(**overrides):
    values = {
        "api_key": "test-key",
        "model": "test-model",
        "timeout_ms": 5000,
        "max_attempts": 3,
        "initial_backoff_seconds": 0.5,
        "max_backoff_seconds": 2.0,
        "max_output_tokens": 1024,
        "temperature": 0.2,
    }
    values.update(overrides)
    return GeminiConfig(**values)


class GeminiProviderTests(unittest.TestCase):
    def test_parses_json_object_and_passes_structured_output_config(self):
        client = FakeClient(['{"ok": true, "count": 10}'])
        provider = GeminiProvider(config(), client=client, sleep=lambda _: None)
        result = provider.generate_json("Taqdimot yarat", response_schema={"type": "OBJECT"})
        self.assertEqual(result, {"ok": True, "count": 10})
        call = client.models.calls[0]
        self.assertEqual(call["model"], "test-model")
        self.assertEqual(call["config"]["response_mime_type"], "application/json")
        self.assertEqual(call["config"]["response_schema"], {"type": "OBJECT"})

    def test_retries_temporary_unavailable_then_succeeds(self):
        client = FakeClient([FakeApiError(503), '{"ok": true}'])
        delays = []
        provider = GeminiProvider(config(), client=client, sleep=delays.append)
        self.assertEqual(provider.generate_json("prompt"), {"ok": True})
        self.assertEqual(len(client.models.calls), 2)
        self.assertEqual(delays, [0.5])

    def test_stops_after_configured_attempt_limit(self):
        client = FakeClient([FakeApiError(503), FakeApiError(503)])
        delays = []
        provider = GeminiProvider(config(max_attempts=2), client=client, sleep=delays.append)
        with self.assertRaises(AIProviderError):
            provider.generate_json("prompt")
        self.assertEqual(len(client.models.calls), 2)
        self.assertEqual(delays, [0.5])

    def test_maps_rate_limit_to_safe_error(self):
        client = FakeClient([FakeApiError(429), FakeApiError(429)])
        provider = GeminiProvider(config(max_attempts=2), client=client, sleep=lambda _: None)
        with self.assertRaises(AIRateLimitError):
            provider.generate_json("prompt")

    def test_maps_timeout_to_safe_error(self):
        client = FakeClient([TimeoutError("timed out")])
        provider = GeminiProvider(config(max_attempts=1), client=client, sleep=lambda _: None)
        with self.assertRaises(AIProviderTimeout):
            provider.generate_json("prompt")

    def test_does_not_retry_invalid_json(self):
        client = FakeClient(["not json", '{"ok": true}'])
        provider = GeminiProvider(config(), client=client, sleep=lambda _: None)
        with self.assertRaises(AIResponseError):
            provider.generate_json("prompt")
        self.assertEqual(len(client.models.calls), 1)

    def test_rejects_non_object_json(self):
        provider = GeminiProvider(config(), client=FakeClient(["[1, 2]"]), sleep=lambda _: None)
        with self.assertRaises(AIResponseError):
            provider.generate_json("prompt")

    def test_rejects_empty_prompt(self):
        provider = GeminiProvider(config(), client=FakeClient([]), sleep=lambda _: None)
        with self.assertRaises(ValueError):
            provider.generate_json(" ")

    def test_requires_api_key_from_environment(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
            with self.assertRaises(AIProviderError):
                GeminiConfig.from_env()

    def test_reads_model_and_timeout_from_environment(self):
        env = {
            "GEMINI_API_KEY": "test-key",
            "GEMINI_MODEL": "custom-model",
            "GEMINI_TIMEOUT_MS": "9000",
            "GEMINI_MAX_ATTEMPTS": "2",
        }
        with patch.dict(os.environ, env, clear=False):
            result = GeminiConfig.from_env()
        self.assertEqual(result.model, "custom-model")
        self.assertEqual(result.timeout_ms, 9000)
        self.assertEqual(result.max_attempts, 2)

    def test_rejects_out_of_range_configuration(self):
        env = {"GEMINI_API_KEY": "test-key", "GEMINI_MAX_ATTEMPTS": "99"}
        with patch.dict(os.environ, env, clear=False):
            with self.assertRaises(AIProviderError):
                GeminiConfig.from_env()


if __name__ == "__main__":
    unittest.main()
