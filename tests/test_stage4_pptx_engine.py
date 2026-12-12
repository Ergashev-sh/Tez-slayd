"""Stage 4 native editable PowerPoint engine tests."""
import io
import unittest
import zipfile

from pptx import Presentation

from services.pptx_engine.icon_renderer import render_icon_png
from services.pptx_engine.layout_drawers import (
    draw_bento_3,
    draw_bento_4,
    draw_big_stats,
    draw_chart,
    draw_comparison,
    draw_cover,
    draw_split_image,
    draw_timeline,
)
from src.export.pptx_native import THEME_PALETTES, build_editable_pptx


class Stage4PptxEngineTests(unittest.TestCase):
    def test_all_stage2_layout_drawers_exist_and_create_native_shapes(self):
        presentation = Presentation()
        blank = presentation.slide_layouts[6]
        palette = THEME_PALETTES["midnight_tech"]
        drawers = (
            (draw_cover, {"title": "Mavzu", "subtitle": "Izoh", "tag": "Tag"}),
            (draw_split_image, {"title": "Mavzu", "body": "Matn"}),
            (draw_bento_3, {"title": "Mavzu", "cards": [
                {"card_title": "A", "card_text": "Matn"} for _ in range(3)
            ]}),
            (draw_bento_4, {"title": "Mavzu", "cards": [
                {"card_title": "A", "card_text": "Matn"} for _ in range(4)
            ]}),
            (draw_timeline, {"title": "Mavzu", "steps": [
                {"step_num": "01", "step_title": "Bosqich", "step_desc": "Izoh"}
                for _ in range(3)
            ]}),
            (draw_big_stats, {"title": "Mavzu", "metrics": [
                {"value": "87%", "label": "Natija", "subtext": "Izoh"}
                for _ in range(3)
            ]}),
            (draw_comparison, {"title": "Mavzu", "left_col": {
                "header": "A", "points": ["A1", "A2", "A3"]
            }, "right_col": {"header": "B", "points": ["B1", "B2", "B3"]}}),
            (draw_chart, {"title": "Mavzu", "insight_text": "Xulosa",
                          "labels": ["A", "B", "C", "D"], "values": [10, 20, 30, 40],
                          "chart_type": "bar"}),
        )
        for drawer, item in drawers:
            slide = presentation.slides.add_slide(blank)
            drawer(slide, item, palette)
            self.assertGreater(len(slide.shapes), 1)

    def test_icon_renderer_returns_cached_transparent_png(self):
        png = render_icon_png("sparkles", "38BDF8")
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertIs(render_icon_png("sparkles", "38BDF8"), render_icon_png("sparkles", "38BDF8"))

    def test_editable_pptx_uses_widescreen_geometry_and_native_slides(self):
        slides = [{
            "role": "content",
            "layout_type": "bento_3",
            "title": f"Slayd {index}",
            "cards": [
                {"card_title": "A", "card_text": "Birinchi"},
                {"card_title": "C", "card_text": "Ikkinchi"},
                {"card_title": "D", "card_text": "Uchinchi"},
            ],
        } for index in range(1, 11)]
        result = build_editable_pptx(slides, "midnight_tech", "Sinov")
        presentation = Presentation(io.BytesIO(result))
        self.assertEqual(len(presentation.slides), 10)
        self.assertLess(abs(presentation.slide_width - 12192000), 2)
        self.assertEqual(presentation.slide_height, 6858000)
        with zipfile.ZipFile(io.BytesIO(result)) as archive:
            xml = b"".join(
                archive.read(name)
                for name in archive.namelist()
                if name.startswith("ppt/slides/slide") and name.endswith(".xml")
            )
            self.assertNotIn(b"<p:pic>", xml)


if __name__ == "__main__":
    unittest.main()
