"""Production configuration guard tests."""

import unittest

from src.config import Settings


def settings(**overrides):
    values = {
        "bot_token": "123456:valid-test-token",
        "admin_id": 123456,
        "gemini_api_key": "test-gemini-key",
        "app_env": "production",
        "app_secret_key": "",
    }
    values.update(overrides)
    return Settings(**values)


class ProductionConfigTests(unittest.TestCase):
    def test_production_requires_primary_admin(self):
        with self.assertRaisesRegex(RuntimeError, "ADMIN_ID"):
            settings(admin_id=None).validate()

    def test_production_requires_gemini_api_key(self):
        with self.assertRaisesRegex(RuntimeError, "GEMINI_API_KEY"):
            settings(gemini_api_key="").validate()

    def test_production_rejects_weak_session_secret(self):
        with self.assertRaisesRegex(RuntimeError, "APP_SECRET_KEY"):
            settings(app_secret_key="change-this-before-deployment").validate()

    def test_production_allows_token_derived_session_secret(self):
        settings(app_secret_key="").validate()

    def test_production_accepts_long_random_session_secret(self):
        settings(app_secret_key="a" * 48).validate()

    def test_development_can_use_example_placeholder_secret(self):
        settings(app_env="development", app_secret_key="change-this-before-deployment").validate()


if __name__ == "__main__":
    unittest.main()
