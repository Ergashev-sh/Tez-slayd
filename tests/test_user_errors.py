import unittest

from src.user_errors import user_facing_generation_error


class UserFacingGenerationErrorTests(unittest.TestCase):
    def test_api_key_error_does_not_expose_configuration_detail(self):
        result = user_facing_generation_error(RuntimeError("GEMINI_API_KEY missing"))
        self.assertIn("Administratorga", result)
        self.assertNotIn("GEMINI_API_KEY", result)

    def test_rate_limit_has_retry_guidance(self):
        result = user_facing_generation_error(RuntimeError("429 RESOURCE_EXHAUSTED"))
        self.assertIn("qayta urinib", result)

    def test_network_error_has_retry_guidance(self):
        result = user_facing_generation_error(TimeoutError("request timed out"))
        self.assertIn("vaqtincha", result)

    def test_unknown_error_hides_internal_details(self):
        result = user_facing_generation_error(RuntimeError("secret-token SQL trace"))
        self.assertNotIn("secret-token", result)
        self.assertNotIn("SQL", result)
        self.assertIn("administratorga", result)


if __name__ == "__main__":
    unittest.main()
