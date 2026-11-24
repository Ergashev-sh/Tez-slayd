import unittest

from src.templates.slide_renderer import MAX_SLIDES, THEMES, render_deck_html


class HtmlSlideRendererTests(unittest.TestCase):
    def test_keeps_legacy_codes_but_uses_one_maximalism_style(self):
        self.assertEqual(len(THEMES), 15)  # Legacy identifiers remain compatible.
        self.assertEqual(set(THEMES.values()), {"Maximalism"})

    def test_renders_twenty_slides_and_escapes_user_text(self):
        slides = [{"role": "content", "title": "<script>alert(1)</script>"} for _ in range(MAX_SLIDES)]
        html = render_deck_html(slides, "academic")
        self.assertIn("20 / 20", html)
        self.assertIn("slide-themes.css", html)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_rejects_more_than_twenty_slides(self):
        with self.assertRaisesRegex(ValueError, "1 tadan 20"):
            render_deck_html([{}] * 21)

    def test_rejects_unknown_theme(self):
        with self.assertRaisesRegex(ValueError, "Noma’lum dizayn"):
            render_deck_html([{}], "neon-rainbow")

    def test_unknown_roles_fall_back_to_content(self):
        html = render_deck_html([{"role": "unsafe", "title": "Xavfsiz"}])
        self.assertIn("role-content", html)


if __name__ == "__main__":
    unittest.main()
