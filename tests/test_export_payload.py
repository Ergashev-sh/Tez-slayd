"""Tests for semantic conversion before browser-based exports."""
import unittest
from types import SimpleNamespace

from src.export.browser import outline_to_render_slides
from src.export.pptx_native import build_editable_pptx, outline_to_native_slides
from src.templates.slide_renderer import render_deck_html


def make_outline(count=10):
    slides = [
        SimpleNamespace(title=f"Slayd {i}", bullets=["Mazmuniy fikr", "Ikkinchi fikr"])
        for i in range(count)
    ]
    return SimpleNamespace(topic="Sinov mavzusi", slide_count=count, slides=slides)


class ExportPayloadTests(unittest.TestCase):
    def test_converts_cover_conclusion_and_thanks_roles(self):
        slides = outline_to_render_slides(make_outline())
        self.assertEqual(len(slides), 10)
        self.assertEqual(slides[0]["role"], "title")
        self.assertEqual(slides[1]["role"], "agenda")
        self.assertEqual(slides[2]["role"], "introduction")
        self.assertEqual(slides[-3]["role"], "conclusion")
        self.assertEqual(slides[-2]["role"], "references")
        self.assertEqual(slides[-1]["role"], "thanks")
        self.assertEqual(slides[0]["subtitle"], "Sinov mavzusi")

    def test_maps_structured_visuals_into_renderer_contract(self):
        outline = make_outline()
        outline.slides[3].visual_type = "chart"
        outline.slides[3].values = [
            {"label": "2024", "value": 12, "unit": "%"},
            {"label": "2025", "value": 18, "unit": "%"},
        ]
        outline.slides[4].visual_type = "table"
        outline.slides[4].rows = [["Ko‘rsatkich", "Qiymat"], ["A", "10"], ["B", "12"]]
        outline.slides[5].visual_type = "comparison"
        outline.slides[5].comparison_sides = [
            {"title": "A", "body": "Birinchi variant"},
            {"title": "B", "body": "Ikkinchi variant"},
        ]
        outline.slides[6].visual_type = "timeline"
        outline.slides[6].steps = [
            {"date": "2024", "title": "Boshlanish", "body": "Birinchi bosqich"},
            {"date": "2025", "title": "Natija", "body": "Ikkinchi bosqich"},
        ]
        slides = outline_to_render_slides(outline)
        self.assertEqual(slides[3]["role"], "chart")
        self.assertEqual(slides[3]["values"][0]["value"], 12)
        self.assertEqual(slides[4]["role"], "table")
        self.assertEqual(slides[5]["comparison_sides"][1]["title"], "B")
        self.assertEqual(slides[6]["steps"][0]["date"], "2024")

    def test_native_payload_uses_shared_universal_layout_planner(self):
        slides = outline_to_native_slides(make_outline())
        self.assertEqual(len(slides), 10)
        self.assertTrue(all(isinstance(item.get("layout_plan"), dict) for item in slides))
        self.assertTrue(all(item.get("layout_type") for item in slides))
        self.assertEqual(slides[0]["layout_type"], "title")
        self.assertEqual(slides[-1]["layout_type"], "thanks")

    def test_rejects_incomplete_outline(self):
        outline = make_outline(10)
        outline.slides = outline.slides[:9]
        with self.assertRaises(ValueError):
            outline_to_render_slides(outline)

    def test_rejects_empty_content_slide(self):
        outline = make_outline()
        outline.slides[3].bullets = []
        with self.assertRaisesRegex(ValueError, "mazmun yetishmayapti"):
            outline_to_render_slides(outline)



    def test_normalized_layout_revision_and_schema_metadata_are_preserved(self):
        outline = make_outline()
        outline.schema_version = "1.0.0"
        outline.revision = "rev-42"
        slides = outline_to_native_slides(outline)
        self.assertTrue(all(item["schema_version"] == "1.0.0" for item in slides))
        self.assertTrue(all(item["revision"] == "rev-42" for item in slides))
        self.assertTrue(all(item["theme_id"] == "academic-blue" for item in slides))
        self.assertTrue(all(item["layout_id"] for item in slides))
        self.assertTrue(all(item["selected_archetype"] == item["layout_plan"]["selected_archetype"] for item in slides))
        html = render_deck_html(slides, theme="academic-blue")
        self.assertIn('data-schema-version="1.0.0"', html)
        self.assertIn('data-revision="rev-42"', html)


    def test_native_pptx_accepts_presenton_palette_and_font(self):
        from io import BytesIO
        from zipfile import ZipFile

        slides = outline_to_native_slides(make_outline(), theme="civic")
        pptx = build_editable_pptx(slides, "civic", "Presenton theme")
        self.assertTrue(pptx.startswith(b"PK"))
        with ZipFile(BytesIO(pptx)) as archive:
            slide_xml = archive.read("ppt/slides/slide2.xml")
            self.assertIn(b"ECECEC", slide_xml)
            self.assertIn(b"Montserrat", slide_xml)

    def test_native_payload_uses_requested_theme_and_rejects_stale_theme(self):
        slides = outline_to_native_slides(make_outline(), theme="business-pro")
        self.assertTrue(all(item["theme_id"] == "business-pro" for item in slides))
        pptx = build_editable_pptx(slides, "business-pro", "Theme contract")
        self.assertTrue(pptx.startswith(b"PK"))
        with self.assertRaisesRegex(ValueError, "theme_id"):
            build_editable_pptx(slides, "royal-indigo", "Stale theme")

if __name__ == "__main__":
    unittest.main()
