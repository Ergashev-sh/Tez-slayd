"""Stage 1 regression guard: local bot entrypoint stays Mini App-only."""
import ast
import pathlib
import unittest


class MiniAppOnlyEntrypointTests(unittest.TestCase):
    def test_main_bot_does_not_mount_legacy_create_or_card_routers(self):
        source = pathlib.Path("main_bot.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        factory = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "create_dispatcher"
        )
        mounted = []
        for node in ast.walk(factory):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == "include_router" and node.args:
                    mounted.append(ast.unparse(node.args[0]))
        self.assertEqual(mounted, ["miniapp_only_router.router"])

        run_bot = next(
            node for node in tree.body
            if isinstance(node, ast.AsyncFunctionDef) and node.name == "run_bot"
        )
        calls_factory = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "create_dispatcher"
            for node in ast.walk(run_bot)
        )
        self.assertTrue(calls_factory, "local polling must use the canonical dispatcher factory")

    def test_card_and_miniapp_settings_are_explicit_and_validated(self):
        source = pathlib.Path("main_bot.py").read_text(encoding="utf-8")
        settings_class = source.split("class Settings:", 1)[1].split("\n\nsettings =", 1)[0]
        self.assertIn('card_number: str = _env("CARD_NUMBER")', settings_class)
        self.assertIn('card_holder: str = _env("CARD_HOLDER")', settings_class)
        self.assertIn('miniapp_url: str = _env("MINIAPP_URL"', settings_class)
        self.assertIn("12 <= len(card_digits) <= 19", settings_class)
        self.assertNotIn("presentation_router", source)
        self.assertNotIn("admin_router", source)
        self.assertNotIn('Command("create")', source)

    def test_readme_does_not_document_create_wizard_or_card_payment(self):
        readme = pathlib.Path("README.md").read_text(encoding="utf-8").lower()
        self.assertNotIn("boshlash uchun: /create", readme)
        self.assertNotIn("card_number", readme)
        self.assertIn("mini app", readme)
        self.assertIn("manual", readme)

    def test_legacy_reply_keyboard_is_removed_and_old_buttons_have_fallbacks(self):
        source = pathlib.Path("miniapp_only_router.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports_reply_keyboard_remove = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "aiogram.types"
            and any(alias.name == "ReplyKeyboardRemove" for alias in node.names)
            for node in ast.walk(tree)
        )
        self.assertTrue(imports_reply_keyboard_remove)
        self.assertIn("ReplyKeyboardRemove()", source)

        for legacy_label in (
            "📱 Mini App",
            "🛠 Admin panel",
            "📑 Mening taqdimotlarim",
            "👤 Profilim",
            "ℹ️ yordam",
        ):
            with self.subTest(label=legacy_label):
                self.assertIn(legacy_label, source)

        self.assertIn("async def legacy_menu_fallback", source)
        self.assertIn("async def help_miniapp", source)
        self.assertIn("reply_markup=_miniapp_keyboard()", source)
        self.assertIn('"/help"', source)
        self.assertIn('"yordam"', source)

    def test_start_removes_old_keyboard_before_showing_miniapp_button(self):
        source = pathlib.Path("miniapp_only_router.py").read_text(encoding="utf-8")
        start_body = source.split("async def start_miniapp", 1)[1].split(
            "@router.message(ReceiptStates.waiting_receipt", 1
        )[0]
        self.assertLess(
            start_body.index("ReplyKeyboardRemove()"),
            start_body.index("reply_markup=_miniapp_keyboard()"),
        )


if __name__ == "__main__":
    unittest.main()
