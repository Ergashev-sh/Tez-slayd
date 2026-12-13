from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
from io import BytesIO

from src.export import presenton_layout_renderer as renderer
from src.export.pptx_native import build_editable_pptx


def _template():
    return {
        "id": "fixture",
        "theme": {
            "colors": {
                "primary": "#112233", "background": "#F0F0F0",
                "card": "#DDDDDD", "stroke": "#777777",
                "primary_text": "#111111", "background_text": "#222222",
                **{f"graph_{i}": f"#{i:02X}{i:02X}{i:02X}" for i in range(10)},
            },
            "fonts": {"textFont": {"name": "Montserrat"}},
        },
        "layouts": [{
            "id": "cover_title_fixture",
            "description": "Cover title and body",
            "components": [{
                "id": "main",
                "position": {"x": 10, "y": 20},
                "elements": [
                    {
                        "type": "vector", "shape": "polygon",
                        "points": [{"x": 0, "y": 0}, {"x": 1280, "y": 0},
                                   {"x": 1280, "y": 720}, {"x": 0, "y": 720}],
                        "closed": True, "fill": {"color": "#EEEEEE"},
                        "stroke": {"color": "#333333", "width": 2},
                    },
                    {
                        "type": "text", "name": "title",
                        "position": {"x": 30, "y": 40},
                        "size": {"width": 800, "height": 160},
                        "font": {"size": 48, "family": "Montserrat", "color": "#111111"},
                        "alignment": {"horizontal": "left", "vertical": "top"},
                        "runs": [{"text": "Original title"}],
                    },
                    {
                        "type": "text", "name": "subtitle",
                        "position": {"x": 30, "y": 220},
                        "size": {"width": 800, "height": 90},
                        "font": {"size": 24, "family": "Montserrat", "color": "#222222"},
                        "runs": [{"text": "Original subtitle"}],
                    },
                ],
            }],
        }],
    }


class PresentonPptxRendererTests(unittest.TestCase):
    def test_1280_by_720_coordinates_convert_to_widescreen_emu(self):
        self.assertEqual(
            renderer.px_to_emu(1280, "x"),
            round(renderer.SLIDE_WIDTH_IN * 914400),
        )
        self.assertEqual(renderer.px_to_emu(720, "y"), round(7.5 * 914400))
        self.assertEqual(
            renderer.px_to_emu(640, "width"),
            round(renderer.SLIDE_WIDTH_IN * 914400 / 2),
        )

    def test_vector_polygon_and_text_are_rendered_as_editable_shapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            theme_dir = root / "fixture"
            theme_dir.mkdir()
            (theme_dir / "template.json").write_text(
                json.dumps(_template()), encoding="utf-8"
            )
            slides = [{"role": "title", "title": "Test sarlavha",
                       "subtitle": "Test izoh", "bullets": []}]
            result = renderer.render_presenton_pptx(
                slides, "fixture", "Fixture deck", template_root=root
            )
            self.assertTrue(result.startswith(b"PK"))
            with ZipFile(BytesIO(result)) as archive:
                self.assertIsNone(archive.testzip())
                xml = archive.read("ppt/slides/slide1.xml")
                self.assertIn(b"Test sarlavha", xml)
                self.assertIn(b"Test izoh", xml)
                self.assertIn(b"sp", xml)
                self.assertNotIn(b"p:pic", xml)

    def test_actual_civic_template_generates_a_ten_slide_deck(self):
        from src.templates import builtin

        template = builtin.load_presenton_template("civic")
        self.assertEqual(template["id"], "civic")
        slides = [
            {"role": "title", "title": "Sinov mavzusi", "subtitle": "Taqdimot"},
            {"role": "agenda", "title": "Reja", "bullets": ["Birinchi", "Ikkinchi"]},
            {"role": "introduction", "title": "Kirish", "body": "Kirish matni", "bullets": []},
            *[
                {"role": "content", "title": f"Mazmun {i}", "bullets": ["Matn"]}
                for i in range(4, 8)
            ],
            {"role": "conclusion", "title": "Xulosa", "bullets": ["Yakun"]},
            {"role": "references", "title": "Manbalar", "bullets": ["Manba"]},
            {"role": "thanks", "title": "Rahmat", "bullets": []},
        ]
        result = renderer.render_presenton_pptx(slides, "civic", "Sinov")
        with ZipFile(BytesIO(result)) as archive:
            self.assertIsNone(archive.testzip())
            slide_names = [
                name for name in archive.namelist()
                if name.startswith("ppt/slides/slide") and name.endswith(".xml")
            ]
            self.assertEqual(len(slide_names), 10)

    def test_renderer_selects_title_and_final_layouts_by_slide_role(self):
        template = _template()
        template["layouts"].extend([
            {"id": "agenda_overview", "description": "Table of contents overview",
             "components": []},
            {"id": "closing_thanks", "description": "Thank you closing slide",
             "components": []},
        ])
        self.assertEqual(
            renderer.select_layout(template, {"role": "agenda"}, 1, 10)["id"],
            "agenda_overview",
        )
        self.assertEqual(
            renderer.select_layout(template, {"role": "thanks"}, 9, 10)["id"],
            "closing_thanks",
        )

    def test_native_export_falls_back_when_presenton_renderer_raises(self):
        slides = [
            {"role": "title", "title": "Mavzu", "subtitle": "Izoh", "bullets": []},
            {"role": "agenda", "title": "Reja", "bullets": ["A", "B"]},
            {"role": "introduction", "title": "Kirish", "bullets": ["A"]},
            *[
                {"role": "content", "title": f"Slayd {i}",
                 "bullets": ["Mazmunli matn"] * 3, "theme_id": "civic"}
                for i in range(4, 8)
            ],
            {"role": "conclusion", "title": "Xulosa", "bullets": ["Yakun"]},
            {"role": "references", "title": "Manbalar", "bullets": ["Manba"]},
            {"role": "thanks", "title": "Rahmat", "bullets": []},
        ]
        with patch("src.export.pptx_native.builtin.is_presenton_template",
                   return_value=True), patch.object(
                       renderer, "render_presenton_pptx",
                       side_effect=RuntimeError("synthetic renderer failure")
                   ):
            result = build_editable_pptx(slides, "civic", "Fallback deck")
        self.assertTrue(result.startswith(b"PK"))
        with ZipFile(BytesIO(result)) as archive:
            self.assertIsNone(archive.testzip())
            slide_names = [
                name for name in archive.namelist()
                if name.startswith("ppt/slides/slide") and name.endswith(".xml")
            ]
            self.assertEqual(len(slide_names), 10)


if __name__ == "__main__":
    unittest.main()
