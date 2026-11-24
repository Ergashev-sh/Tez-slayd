from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class HtmlSlideStylesTests(unittest.TestCase):
    def test_standalone_slide_css_does_not_contain_miniapp_layout(self):
        slide_css = (ROOT / "src/static/css/slide-themes.css").read_text(encoding="utf-8")
        self.assertIn("Maximalism slide system", slide_css)
        self.assertIn(".slide{", slide_css)
        self.assertNotIn(".app-shell", slide_css)
        self.assertNotIn("color-scheme:dark", slide_css)

    def test_miniapp_layout_is_loaded_separately(self):
        miniapp_css = (ROOT / "src/static/css/miniapp.css").read_text(encoding="utf-8")
        preview_html = (ROOT / "src/templates/preview.html").read_text(encoding="utf-8")
        self.assertIn(".app-shell", miniapp_css)
        self.assertIn("css/slide-themes.css", preview_html)
        self.assertIn("css/miniapp.css", preview_html)

    def test_standalone_renderer_loads_only_slide_styles(self):
        renderer = (ROOT / "src/templates/slide_renderer.py").read_text(encoding="utf-8")
        self.assertIn("/static/css/slide-themes.css", renderer)
        self.assertNotIn("miniapp.css", renderer)


if __name__ == "__main__":
    unittest.main()
