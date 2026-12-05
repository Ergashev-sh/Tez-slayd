"""Regression tests for transient Gemini failure classification."""
import unittest

from main_bot import _is_retryable


class RetryClassificationTests(unittest.TestCase):
    def test_retries_known_http_status_codes(self):
        for message in ("HTTP 429", "503 UNAVAILABLE", "upstream returned 504"):
            with self.subTest(message=message):
                self.assertTrue(_is_retryable(RuntimeError(message)))

    def test_does_not_match_status_code_as_a_substring(self):
        for message in ("1503 internal id", "error 5030", "5000 records"):
            with self.subTest(message=message):
                self.assertFalse(_is_retryable(RuntimeError(message)))

    def test_retries_common_timeout_and_network_phrases(self):
        for message in (
            "TimeoutError",
            "The read operation timed out",
            "DEADLINE_EXCEEDED",
            "connection reset by peer",
        ):
            with self.subTest(message=message):
                self.assertTrue(_is_retryable(RuntimeError(message)))

    def test_does_not_retry_permanent_validation_errors(self):
        self.assertFalse(_is_retryable(ValueError("invalid JSON schema")))


if __name__ == "__main__":
    unittest.main()
