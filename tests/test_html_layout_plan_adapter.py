import unittest

from src.templates.slide_renderer import render_deck_html


class HtmlSlideRendererLayoutPlanTests(unittest.TestCase):
    def test_layout_plan_metadata_is_consumed_without_changing_theme(self):
        slides = [{"role": "content", "title": "Sarlavha", "body": "Matn"}]
        plan = {"plans": [{"output_slide": 1, "selected_archetype": "two_column",
                           "source_template_slide": 7}]}
        html = render_deck_html(slides, theme="academic", layout_plan=plan)
        self.assertIn('data-layout="two_column"', html)
        self.assertIn('data-template-slide="7"', html)
        self.assertIn('theme-academic', html)
        self.assertIn("Sarlavha", html)

    def test_invalid_or_missing_plan_keeps_legacy_rendering(self):
        slides = [{"role": "title", "title": "Mavzu"}]
        html = render_deck_html(slides, layout_plan={"plans": "invalid"})
        self.assertIn('role-title', html)
        self.assertNotIn("data-template-slide", html)


if __name__ == "__main__":
    unittest.main()
