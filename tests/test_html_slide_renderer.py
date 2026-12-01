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



    def test_html_renderer_selects_semantic_layouts_and_renders_comparison(self):
        html = render_deck_html([{
            "kind": "content", "intent": "comparison", "title": "Ikki yondashuv",
            "comparison_sides": [
                {"title": "A usuli", "body": "Birinchi yondashuv"},
                {"title": "B usuli", "body": "Ikkinchi yondashuv"},
            ],
        }])
        self.assertIn('data-layout="comparison"', html)
        self.assertIn("comparison-grid", html)
        self.assertIn("A usuli", html)
        self.assertIn("B usuli", html)

    def test_html_renderer_uses_ordered_steps_and_timeline_layout(self):
        html = render_deck_html([{
            "kind": "content", "intent": "timeline", "title": "Jarayon",
            "events": [{"date": "2020", "title": "Boshlanish"}, {"date": "2024", "title": "Natija"}],
        }])
        self.assertIn('data-layout="timeline"', html)
        self.assertIn('class="sequence-list"', html)

    def test_invalid_chart_values_never_create_fake_bars(self):
        html = render_deck_html([{
            "role": "chart", "title": "Noto‘g‘ri qiymatlar",
            "values": ["ko‘p", "kam"],
        }])
        self.assertNotIn('class="chart-bars"', html)

    def test_valid_numeric_chart_renders_actual_values(self):
        html = render_deck_html([{
            "role": "chart", "title": "O‘sish",
            "values": [{"label": "2024", "value": 10, "unit": "foiz"},
                       {"label": "2025", "value": 15, "unit": "foiz"}],
        }])
        self.assertIn('data-layout="chart"', html)
        self.assertIn("2024", html)
        self.assertIn("2025", html)
        self.assertIn('class="chart-bars"', html)

    def test_invalid_layout_plan_falls_back_to_generated_plan(self):
        html = render_deck_html(
            [{"role": "content", "intent": "comparison",
              "comparison_sides": ["A", "B"]}],
            layout_plan={"plans": [{"selected_archetype": "fake"}]},
        )
        self.assertIn('data-layout="comparison"', html)




    def test_invalid_table_rows_fall_back_without_rendering_table(self):
        html = render_deck_html([{
            "role": "table", "title": "Jadval",
            "rows": [["A", "B"], ["C"]],
        }])
        self.assertNotIn("<table>", html)

    def test_empty_comparison_sides_do_not_render_comparison_layout(self):
        html = render_deck_html([{
            "role": "content", "intent": "comparison",
            "comparison_sides": ["", {}],
        }])
        self.assertNotIn("comparison-grid", html)
        self.assertIn('data-layout="single_focus"', html)

    def test_empty_timeline_events_do_not_render_sequence_layout(self):
        html = render_deck_html([{
            "role": "content", "intent": "timeline",
            "events": ["", {}],
        }])
        self.assertNotIn("sequence-list", html)
        self.assertIn('data-layout="single_focus"', html)



if __name__ == "__main__":
    unittest.main()
