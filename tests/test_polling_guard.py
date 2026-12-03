"""main_bot.py's polling entrypoint must refuse to run as a second,
conflicting runtime in production (webhook_app.py/wsgi.py is the single
canonical production runtime)."""
import os
import unittest

from main_bot import Settings


class PollingGuardTests(unittest.TestCase):
    def setUp(self):
        self._prev = os.environ.pop("ALLOW_POLLING", None)

    def tearDown(self):
        if self._prev is not None:
            os.environ["ALLOW_POLLING"] = self._prev
        else:
            os.environ.pop("ALLOW_POLLING", None)

    def test_rejected_in_production_without_explicit_opt_in(self):
        settings = Settings(app_env="production")
        with self.assertRaises(RuntimeError):
            settings.require_polling_allowed()

    def test_allowed_in_development(self):
        settings = Settings(app_env="development")
        settings.require_polling_allowed()  # must not raise

    def test_allowed_in_production_with_explicit_opt_in(self):
        os.environ["ALLOW_POLLING"] = "1"
        settings = Settings(app_env="production")
        settings.require_polling_allowed()  # must not raise


if __name__ == "__main__":
    unittest.main()
