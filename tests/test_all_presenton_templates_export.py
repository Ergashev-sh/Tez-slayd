"""Regression coverage for every imported Presenton template at production deck sizes."""
from __future__ import annotations

import io
import json
import unittest
import zipfile
from pathlib import Path

from pptx import Presentation

from src.export import presenton_layout_renderer


ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "src" / "templates" / "presenton" / "registry.json"


class AllPresentonTemplatesExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
        cls.template_ids = tuple(cls.registry.get("templates", {}))

    def test_all_sixteen_presenton_templates_export_10_and_25_slides(self):
        self.assertEqual(len(self.template_ids), 16, "Presenton registry should contain all 16 templates")
        for template_id in self.template_ids:
            with self.subTest(template=template_id):
                template = presenton_layout_renderer.load_template(template_id)
                self.assertIsInstance(template, dict)
                for slide_count in (10, 25):
                    with self.subTest(slide_count=slide_count):
                        deck = Presentation()
                        deck.slide_width = 12192000
                        deck.slide_height = 6858000
                        blank = deck.slide_layouts[6]
                        for index in range(1, slide_count + 1):
                            item = {
                                "role": "content",
                                "selected_archetype": "single_focus",
                                "title": f"{template_id} — {index}-slayd",
                                "body": f"{index}-slayd uchun sinov matni.",
                                "bullets": ["Birinchi muhim fikr", "Ikkinchi muhim fikr"],
                                "layout_plan": {"selected_archetype": "single_focus"},
                            }
                            slide = deck.slides.add_slide(blank)
                            presenton_layout_renderer.render_slide(
                                slide, item, index, slide_count, template_id, template,
                                f"Presenton regression: {template_id}",
                            )
                        buffer = io.BytesIO()
                        deck.save(buffer)
                        payload = buffer.getvalue()
                        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                            self.assertIsNone(archive.testzip())
                            slides = [
                                name for name in archive.namelist()
                                if name.startswith("ppt/slides/slide") and name.endswith(".xml")
                            ]
                            self.assertEqual(len(slides), slide_count)
                        presenton_layout_renderer.clear_cache()


if __name__ == "__main__":
    unittest.main()
