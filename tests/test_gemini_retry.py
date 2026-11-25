"""Tests for bounded Gemini API retry behavior."""
import unittest
from unittest.mock import patch

import src.gemini_retry as gemini_retry
from src.gemini_retry import call_with_retry


class TemporaryAPIError(Exception):
    status_code = 503


class PermanentAPIError(Exception):
    status_code = 400


class GeminiRetryTests(unittest.TestCase):
    def setUp(self):
        # The quota guard is process-wide in production; isolate each unit test.
        guard = patch.object(gemini_retry, '_QUOTA_BLOCKED_UNTIL', 0.0)
        guard.start()
        self.addCleanup(guard.stop)

    def test_retries_transient_error_then_returns_result(self):
        calls = []
        delays = []

        def operation():
            calls.append(True)
            if len(calls) < 3:
                raise TemporaryAPIError("temporary")
            return "ok"

        result = call_with_retry(operation, sleep=delays.append)

        self.assertEqual(result, "ok")
        self.assertEqual(len(calls), 3)
        self.assertEqual(delays, [2.0, 4.0])

    def test_does_not_retry_permanent_error(self):
        calls = []

        def operation():
            calls.append(True)
            raise PermanentAPIError("bad request")

        with self.assertRaises(PermanentAPIError):
            call_with_retry(operation, sleep=lambda _: self.fail("retry bo‘lmasligi kerak"))

        self.assertEqual(len(calls), 1)

    def test_stops_after_attempt_limit(self):
        calls = []

        def operation():
            calls.append(True)
            raise TemporaryAPIError("temporary")

        with self.assertRaises(TemporaryAPIError):
            call_with_retry(operation, attempts=2, sleep=lambda _: None)

        self.assertEqual(len(calls), 2)

    def test_parses_fractional_retry_after_duration(self):
        from src.gemini_retry import _retry_after_seconds

        self.assertAlmostEqual(
            _retry_after_seconds(RuntimeError("Please retry in 1.5h")),
            5400.0,
        )
        self.assertAlmostEqual(
            _retry_after_seconds(RuntimeError("Please retry in 2.5m")),
            150.0,
        )

    def test_rejects_zero_attempts(self):
        with self.assertRaises(ValueError):
            call_with_retry(lambda: None, attempts=0)

    def test_generate_content_with_retry_keeps_retry_options_out_of_sdk_kwargs(self):
        from src.gemini_retry import generate_content_with_retry

        class Models:
            def __init__(self):
                self.calls = []

            def generate_content(self, **kwargs):
                self.calls.append(kwargs)
                if len(self.calls) == 1:
                    raise TemporaryAPIError("503 temporarily unavailable")
                return "ok"

        class Client:
            def __init__(self):
                self.models = Models()

        client = Client()
        delays = []
        from unittest.mock import patch
        with patch("src.gemini_retry.call_with_retry") as retry_call:
            retry_call.side_effect = lambda operation, **opts: operation()
            result = generate_content_with_retry(
                client, attempts=5, base_delay=5.0, model="gemini-test", contents="hello"
            )

        self.assertEqual(result, "ok")
        self.assertEqual(client.models.calls, [
            {"model": "gemini-test", "contents": "hello"}
        ])
        self.assertEqual(retry_call.call_args.kwargs["attempts"], 5)
        self.assertEqual(retry_call.call_args.kwargs["base_delay"], 5.0)


if __name__ == "__main__":
    unittest.main()
