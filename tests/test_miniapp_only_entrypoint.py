"""Stage 1 regression guard: local bot entrypoint stays Mini App-only."""
import ast
import pathlib
import unittest


class MiniAppOnlyEntrypointTests(unittest.TestCase):
    def test_main_bot_does_not_mount_legacy_create_or_card_routers(self):
        source = pathlib.Path("main_bot.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        run_bot = next(
            node for node in tree.body
            if isinstance(node, ast.AsyncFunctionDef) and node.name == "run_bot"
        )
        mounted = []
        for node in ast.walk(run_bot):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == "include_router" and node.args:
                    mounted.append(ast.unparse(node.args[0]))
        self.assertEqual(mounted, ["miniapp_only_router.router"])

    def test_old_card_settings_are_not_part_of_runtime_settings(self):
        source = pathlib.Path("main_bot.py").read_text(encoding="utf-8")
        settings_class = source.split("class Settings:", 1)[1].split("\n\nsettings =", 1)[0]
        self.assertNotIn("CARD_NUMBER", settings_class)
        self.assertNotIn("CARD_HOLDER", settings_class)
        self.assertNotIn("card_number", source)
        self.assertNotIn("card_holder", source)
        self.assertNotIn("presentation_router", source)
        self.assertNotIn("admin_router", source)
        self.assertNotIn("Command(\"create\")", source)

    def test_readme_does_not_document_create_wizard_or_card_payment(self):
        readme = pathlib.Path("README.md").read_text(encoding="utf-8").lower()
        self.assertNotIn("boshlash uchun: /create", readme)
        self.assertNotIn("card_number", readme)
        self.assertIn("mini app", readme)
        self.assertIn("manual", readme)


if __name__ == "__main__":
    unittest.main()
