"""Regression guard for the Mini App-only Telegram entrypoint and chat menu."""
import ast
import pathlib
import unittest


class MiniAppOnlyEntrypointTests(unittest.TestCase):
    def test_main_bot_mounts_only_the_canonical_router(self):
        source = pathlib.Path("main_bot.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        factory = next(node for node in tree.body
                       if isinstance(node, ast.FunctionDef) and node.name == "create_dispatcher")
        mounted = [
            ast.unparse(node.args[0])
            for node in ast.walk(factory)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "include_router" and node.args
        ]
        self.assertEqual(mounted, ["miniapp_only_router.router"])

    def test_miniapp_settings_and_no_legacy_order_router(self):
        source = pathlib.Path("main_bot.py").read_text(encoding="utf-8")
        settings_class = source.split("class Settings:", 1)[1].split("\n\nsettings =", 1)[0]
        self.assertIn('miniapp_url: str = _env("MINIAPP_URL"', settings_class)
        self.assertNotIn("presentation_router", source)
        self.assertNotIn("admin_router", source)
        self.assertNotIn('Command("create")', source)

    def test_chat_menu_and_commands_are_registered(self):
        source = pathlib.Path("miniapp_only_router.py").read_text(encoding="utf-8")
        for label in (
            "📱 Mini App", "🛠 Admin panel", "📑 Mening taqdimotlarim",
            "👤 Profilim", "💰 Balans", "❓ Yordam",
        ):
            with self.subTest(label=label):
                self.assertIn(label, source)
        for command in ('Command("help")', 'Command("menu", "app", "profile", "presentations")',
                        'Command("admin")', "CommandStart()"):
            with self.subTest(command=command):
                self.assertIn(command, source)
        self.assertIn("ReplyKeyboardMarkup(", source)
        self.assertIn("is_persistent=True", source)
        self.assertIn("WebAppInfo(url=MINIAPP_URL)", source)

    def test_admin_command_is_restricted(self):
        source = pathlib.Path("miniapp_only_router.py").read_text(encoding="utf-8")
        self.assertIn("async def open_admin_menu", source)
        self.assertIn("main_bot.settings.admin_id != user.id", source)

    def test_receipt_flow_still_requires_payment_deep_link(self):
        source = pathlib.Path("miniapp_only_router.py").read_text(encoding="utf-8")
        self.assertIn('payload.startswith("receipt_")', source)
        self.assertIn("ReceiptStates.waiting_receipt", source)
        self.assertIn("wallet.attach_receipt(", source)


if __name__ == "__main__":
    unittest.main()
