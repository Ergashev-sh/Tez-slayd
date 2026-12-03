"""Regression tests for isolated New dizayn slide renderer CSS."""

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CSS_PATH = ROOT / "New dizayn" / "src" / "static" / "css" / "slide-renderer.css"


class NewDizaynSlideRendererCssTests(unittest.TestCase):
    def test_print_geometry_is_sixteen_to_nine(self) -> None:
        css = CSS_PATH.read_text(encoding="utf-8")
        self.assertIn("@page", css)
        self.assertIn("size: 13.333333in 7.5in", css)
        self.assertIn("width: 13.333333in", css)
        self.assertIn("height: 7.5in", css)

    def test_all_current_templates_have_slide_styles(self) -> None:
        css = CSS_PATH.read_text(encoding="utf-8")
        for theme in (
            "academic-blue",
            "business-pro",
            "minimalist-light",
            "tech-cyan",
            "emerald-edu",
            "royal-indigo",
        ):
            with self.subTest(theme=theme):
                self.assertIn(f".slide.theme-{theme}", css)

    def test_styles_are_isolated_from_miniapp_shell(self) -> None:
        css = CSS_PATH.read_text(encoding="utf-8")
        self.assertNotIn(".app-shell", css)
        self.assertNotIn(".app-header", css)
        self.assertIn(".slide-footer", css)


if __name__ == "__main__":
    unittest.main()
