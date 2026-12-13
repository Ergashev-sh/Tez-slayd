"""Regression coverage for every imported Presenton template at production deck sizes."""
from __future__ import annotations

import io
import json
import unittest
import zipfile
from pathlib import Path

from src.export.pptx_native import build_editable_pptx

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
                for slide_count in (10, 25):
                    with self.subTest(slide_count=slide_count):
                        slides = []
                        for index in range(1, slide_count + 1):
                            role = (
                                "title" if index == 1 else
                                "thanks" if index == slide_count else
                                "references" if index == slide_count - 1 else
                                "conclusion" if index == slide_count - 2 else
                                "content"
                            )
                            slides.append({
                                "role": role,
                                "selected_archetype": "single_focus",
                                "theme_id": template_id,
                                "title": f"{template_id} — {index}-slayd",
                                "body": f"{index}-slayd uchun sinov matni.",
                                "bullets": [] if role == "thanks" else [
                                    "Birinchi muhim fikr", "Ikkinchi muhim fikr"
                                ],
                                "layout_plan": {"selected_archetype": "single_focus"},
                            })
                        payload = build_editable_pptx(
                            slides, template_id, f"Presenton regression: {template_id}"
                        )
                        self.assertIsInstance(payload, bytes)
                        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                            self.assertIsNone(archive.testzip())
                            names = [
                                name for name in archive.namelist()
                                if name.startswith("ppt/slides/slide") and name.endswith(".xml")
                            ]
                            self.assertEqual(len(names), slide_count)


if __name__ == "__main__":
    unittest.main()
