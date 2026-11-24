from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class HtmlSlideStylesTests(unittest.TestCase):
    def test_slide_css_is_scoped_and_maximalist(self):
        css = (ROOT / "src/static/css/slide-themes.css").read_text(encoding="utf-8")
        self.assertIn("Maximalism slide design system", css)
        self.assertIn(".slide{", css)
        self.assertIn(".slide h1", css)
        self.assertIn(".slide li", css)
        self.assertNotIn(".app-shell", css)
        self.assertNotIn("color-scheme:dark", css)
        for forbidden in ("\nh1{", "\nli{", "\ntable{", "\ntd{", "\nbody{"):
            self.assertNotIn(forbidden, css)

    def test_miniapp_styles_are_separate_and_both_links_are_valid(self):
        mini = (ROOT / "src/static/css/miniapp.css").read_text(encoding="utf-8")
        html = (ROOT / "src/templates/preview.html").read_text(encoding="utf-8")
        self.assertIn(".app-shell", mini)
        self.assertIn("css/slide-themes.css", html)
        self.assertIn("css/miniapp.css", html)
        self.assertEqual(html.count('rel="stylesheet"'), 2)
        self.assertIn("15themes1", html)
        self.assertIn("20261124-bigui1", html)

    def test_standalone_renderer_loads_only_slide_styles(self):
        renderer = (ROOT / "src/templates/slide_renderer.py").read_text(encoding="utf-8")
        self.assertIn("/static/css/slide-themes.css", renderer)
        self.assertNotIn("miniapp.css", renderer)

    def test_all_fifteen_html_themes_have_independent_palettes(self):
        css = (ROOT / "src/static/css/slide-themes.css").read_text(encoding="utf-8")
        renderer = (ROOT / "src/templates/slide_renderer.py").read_text(encoding="utf-8")
        theme_codes = (
            "minimal", "professional", "modern", "corporate", "gradient",
            "dark", "academic", "creative", "editorial", "swiss",
            "glass", "nature", "luxury", "tech", "warm",
        )
        for theme in theme_codes:
            with self.subTest(theme=theme):
                self.assertIn(f".slide.theme-{theme}{{", css)
                self.assertIn(f'"{theme}":', renderer)
        self.assertIn("Fifteen independent palettes", css)

    def test_all_slide_roles_have_style_coverage(self):
        css = (ROOT / "src/static/css/slide-themes.css").read_text(encoding="utf-8")
        for role in ("title", "agenda", "introduction", "content", "image",
                     "table", "chart", "conclusion", "references", "thanks"):
            with self.subTest(role=role):
                self.assertIn(f"role-{role}", css)


if __name__ == "__main__":
    unittest.main()
