"""Stage 3 modular Mini App layout renderer checks."""
import unittest
from pathlib import Path

from src.templates.slide_renderer import render_deck_html


ROOT = Path(__file__).resolve().parents[1]
LAYOUTS = (
    "cover",
    "split_image",
    "bento_3",
    "bento_4",
    "timeline_steps",
    "big_stats",
    "comparison",
    "chart_insight",
)


def sample_layout_slides() -> list[dict]:
    slides = []
    for index in range(10):
        layout_type = LAYOUTS[index % len(LAYOUTS)]
        slide = {
            "role": "content",
            "layout_type": layout_type,
            "title": f"Slayd {index + 1}",
        }
        if layout_type == "cover":
            slide.update(tag="AI", subtitle="Boshlang‘ich izoh")
        elif layout_type == "split_image":
            slide.update(body="Qisqa tavsif", highlights=["Birinchi", "Ikkinchi"])
        elif layout_type in {"bento_3", "bento_4"}:
            count = 3 if layout_type == "bento_3" else 4
            slide["cards"] = [
                {"icon": "sparkles", "card_title": f"Karta {item}",
                 "card_text": "Karta matni"}
                for item in range(1, count + 1)
            ]
        elif layout_type == "timeline_steps":
            slide["steps"] = [
                {"step_num": f"{item:02d}", "step_title": f"Bosqich {item}",
                 "step_desc": "Bosqich tavsifi"}
                for item in range(1, 4)
            ]
        elif layout_type == "big_stats":
            slide["metrics"] = [
                {"value": f"{item}x", "label": "Ko‘rsatkich", "subtext": "Izoh"}
                for item in range(1, 4)
            ]
        elif layout_type == "comparison":
            slide["left_col"] = {"header": "A", "points": ["A1", "A2", "A3"]}
            slide["right_col"] = {"header": "B", "points": ["B1", "B2", "B3"]}
        else:
            slide.update(
                insight_text="Muhim natija",
                chart_type="bar",
                labels=["A", "B", "C", "D"],
                values=[10, 20, 30, 40],
            )
        slides.append(slide)
    return slides


class Stage3LayoutComponentTests(unittest.TestCase):
    def test_layout_template_files_exist(self):
        layouts_dir = ROOT / "src" / "templates" / "layouts"
        for layout in LAYOUTS:
            path = layouts_dir / f"{layout}.html"
            self.assertTrue(path.is_file())
            html = path.read_text(encoding="utf-8")
            self.assertIn(f'data-layout-type="{layout}"', html)

    def test_css_contains_card_icons_metrics_and_mobile_breakpoints(self):
        css = (
            ROOT / "New dizayn" / "src" / "static" / "css"
            / "layout-components.css"
        ).read_text(encoding="utf-8")
        self.assertIn(".gamma-card", css)
        self.assertIn(".gamma-card-icon", css)
        self.assertIn(".gamma-metric-value", css)
        self.assertIn("@media (max-width: 760px)", css)

    def test_deck_renders_all_layout_types_with_edit_and_reroll_controls(self):
        html = render_deck_html(sample_layout_slides(), "academic-blue")
        for layout in LAYOUTS:
            self.assertIn(f'data-layout-type="{layout}"', html)
        self.assertIn('contenteditable="true"', html)
        self.assertIn("Layoutni o‘zgartirish", html)

    def test_theme_palette_and_presentation_theme_css_exist(self):
        preview = (
            ROOT / "New dizayn" / "src" / "templates" / "preview.html"
        ).read_text(encoding="utf-8")
        js = (
            ROOT / "New dizayn" / "src" / "static" / "js" / "slide-preview.js"
        ).read_text(encoding="utf-8")
        css = (
            ROOT / "New dizayn" / "src" / "static" / "css" / "themes.css"
        ).read_text(encoding="utf-8")
        self.assertIn("presentationThemeSwitcher", preview)
        self.assertIn("data-presentation-theme", preview)
        self.assertIn("setAttribute(", js)
        self.assertIn(':root[data-theme="midnight_tech"]', css)


if __name__ == "__main__":
    unittest.main()
