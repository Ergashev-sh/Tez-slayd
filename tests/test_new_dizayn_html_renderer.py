"""Tests for the isolated HTML/CSS slide renderer using New dizayn themes."""

import unittest

from src.templates.slide_renderer import THEMES, render_deck_html


def sample_slides(count: int = 10) -> list[dict]:
    roles = ["title", "agenda", "introduction"]
    roles += ["content"] * max(0, count - 6)
    roles += ["conclusion", "references", "thanks"]
    roles = roles[:count]
    slides = []
    for number, role in enumerate(roles, start=1):
        slides.append({
            "role": role,
            "title": f"Slayd {number}",
            "subtitle": "Qisqa izoh" if role == "title" else "",
            "bullets": ["Birinchi fikr", "Ikkinchi fikr"],
        })
    return slides


class NewDizaynHtmlRendererTests(unittest.TestCase):
    def test_accepts_only_six_current_miniapp_themes(self) -> None:
        self.assertEqual(
            set(THEMES),
            {
                "academic-blue",
                "business-pro",
                "minimalist-light",
                "tech-cyan",
                "emerald-edu",
                "royal-indigo",
            },
        )

    def test_renders_ten_to_twenty_five_slides(self) -> None:
        for count in (10, 15, 25):
            with self.subTest(count=count):
                html = render_deck_html(sample_slides(count), "academic-blue")
                self.assertIn(f"{count:02d} / {count}", html)
                self.assertEqual(html.count('<article class="slide '), count)

    def test_rejects_slide_counts_outside_release_range(self) -> None:
        with self.assertRaisesRegex(ValueError, "10 tadan 25"):
            render_deck_html(sample_slides(9), "academic-blue")
        with self.assertRaisesRegex(ValueError, "10 tadan 25"):
            render_deck_html(sample_slides(26), "academic-blue")

    def test_rejects_unknown_theme(self) -> None:
        with self.assertRaisesRegex(ValueError, "Noma’lum dizayn"):
            render_deck_html(sample_slides(), "gamma-theme")

    def test_escapes_untrusted_user_text(self) -> None:
        slides = sample_slides()
        slides[3]["title"] = "<script>alert('x')</script>"
        slides[3]["bullets"] = ["<img src=x onerror=alert(1)>"]
        html = render_deck_html(slides, "minimalist-light")
        self.assertNotIn("<script>alert", html)
        self.assertNotIn("<img src=x", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("&lt;img", html)

    def test_consumes_valid_layout_plan_without_changing_theme(self) -> None:
        plan = {
            "plans": [
                {
                    "output_slide": number,
                    "selected_archetype": "two_column",
                    "source_template_slide": number + 10,
                }
                for number in range(1, 11)
            ]
        }
        html = render_deck_html(
            sample_slides(),
            theme="royal-indigo",
            layout_plan=plan,
        )
        self.assertIn("theme-royal-indigo", html)
        self.assertIn('data-layout="two_column"', html)
        self.assertIn('data-template-slide="11"', html)

    def test_manifest_layout_id_is_embedded_in_each_rendered_slide(self) -> None:
        html = render_deck_html(sample_slides(), "academic-blue")
        self.assertIn('data-layout-id="academic-blue:title:v1"', html)
        self.assertIn('data-layout-id="academic-blue:agenda:v1"', html)
        self.assertIn('data-layout-id="academic-blue:thanks:v1"', html)
        self.assertIn('data-layout-regions="title,subtitle"', html)
        self.assertIn('data-layout-capacity-words="44"', html)

    def test_capacity_overflow_is_reported_in_rendered_slide_metadata(self) -> None:
        slides = sample_slides()
        slides[3]["bullets"] = ["uzun mazmun " * 60]
        html = render_deck_html(slides, "academic-blue")
        self.assertIn('data-layout-overflow="true"', html)
        self.assertIn('data-layout-id="academic-blue:single_focus:v1"', html)

    def test_invalid_layout_plan_uses_safe_generated_plan(self) -> None:
        html = render_deck_html(
            sample_slides(),
            layout_plan={"plans": "not-a-list"},
        )
        self.assertIn("theme-academic-blue", html)
        self.assertIn('role-title', html)
        self.assertNotIn("data-template-slide", html)


if __name__ == "__main__":
    unittest.main()
