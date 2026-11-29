import unittest

from src.templates.slide_renderer import MAX_SLIDES, THEMES, render_deck_html


class HtmlSlideRendererTests(unittest.TestCase):
    def test_keeps_fifteen_legacy_codes_with_distinct_design_names(self):
        self.assertEqual(len(THEMES), 15)  # Existing identifiers remain compatible.
        self.assertEqual(len(set(THEMES.values())), 15)
        html = render_deck_html([{"role": "title", "title": "Sinov"}], "academic")
        self.assertIn("theme-academic", html)

    def test_renders_twenty_five_slides_and_escapes_user_text(self):
        slides = [{"role": "content", "title": "<script>alert(1)</script>"} for _ in range(MAX_SLIDES)]
        html = render_deck_html(slides, "academic")
        self.assertIn("25 / 25", html)
        self.assertIn("pptx-themes.css", html)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_rejects_more_than_twenty_five_slides(self):
        with self.assertRaisesRegex(ValueError, "1 tadan 25"):
            render_deck_html([{}] * 26)

    def test_rejects_unknown_theme(self):
        with self.assertRaisesRegex(ValueError, "Noma’lum dizayn"):
            render_deck_html([{}], "neon-rainbow")

    def test_unknown_roles_fall_back_to_content(self):
        html = render_deck_html([{"role": "unsafe", "title": "Xavfsiz"}])
        self.assertIn("role-content", html)


if __name__ == "__main__":
    unittest.main()
