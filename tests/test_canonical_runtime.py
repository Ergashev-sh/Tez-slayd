"""Stage 1 (runtime unification) regression guard.

Tez Slayd previously carried two unrelated bot runtimes side by side:

  1. The production runtime: main_bot.py + webhook_app.py + wsgi.py +
     miniapp_only_router.py, wired to Telegram via webhook and already
     covered by test_webhook_startup_guard.py / test_polling_guard.py.
  2. An orphaned early prototype: src/main.py (aiogram polling) with its
     own src/bot/handlers/*, src/generator/* (Gemini + python-pptx) and
     src/database/db.py — never imported by any production module, any
     other test, any GitHub Actions workflow, or wsgi.py.

The audit in YAKUNIY_TEXNIK_TOPSHIRIQ.md (bosqich 1) found zero references
to the prototype outside itself, so it was removed rather than merged:
there was no unique business logic to preserve, and its presence was the
exact "ikkita bot entrypoint" risk the document flags as CRITICAL.

This test locks that decision in so a future change cannot silently
reintroduce a second runtime: wsgi.py/webhook_app.py must remain
importable on their own, and the retired modules must no longer exist.
"""

import importlib.util
import unittest


class CanonicalRuntimeTests(unittest.TestCase):
    def test_wsgi_application_imports_and_is_truthy(self):
        from wsgi import application

        self.assertTrue(application)

    def test_webhook_app_is_the_single_flask_entrypoint(self):
        import webhook_app

        self.assertIsNotNone(webhook_app.app)
        # The webhook route and health check are the only runtime-starting
        # endpoints; miniapp routes are registered on the same app by wsgi.py.
        self.assertIn(webhook_app.WEBHOOK_PATH, [rule.rule for rule in webhook_app.app.url_map.iter_rules()])

    def test_retired_prototype_modules_no_longer_exist(self):
        retired = [
            "src.main",
            "src.bot.handlers",
            "src.bot.handlers.presentation",
            "src.bot.handlers.start",
            "src.generator",
            "src.generator.gemini",
            "src.generator.builder",
            "src.database",
            "src.database.db",
            "src.config",
        ]
        for dotted_name in retired:
            with self.subTest(module=dotted_name):
                try:
                    spec = importlib.util.find_spec(dotted_name)
                except ModuleNotFoundError:
                    # The parent package itself no longer exists (e.g.
                    # src.generator.gemini once src/generator/ is gone);
                    # that is exactly the removed state we're asserting.
                    spec = None
                self.assertIsNone(
                    spec,
                    f"{dotted_name} should have been removed in stage 1 "
                    "(unused prototype superseded by main_bot.py/webhook_app.py)",
                )

    def test_dispatcher_factory_uses_one_miniapp_router_and_sqlite_fsm(self):
        from main_bot import create_dispatcher
        from src.bot.storage import SQLiteStorage

        dispatcher = create_dispatcher()
        self.assertIsInstance(dispatcher.storage, SQLiteStorage)
        self.assertEqual(
            [router.name for router in dispatcher.sub_routers],
            ["miniapp_only"],
        )


if __name__ == "__main__":
    unittest.main()
