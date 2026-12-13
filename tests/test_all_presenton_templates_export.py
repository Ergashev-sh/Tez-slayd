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


    def test_horizon_25_slide_business_plan_replaces_demo_copy_and_maps_cards_once(self):
        from pptx import Presentation

        slides = []
        for index in range(1, 26):
            role = "title" if index == 1 else "thanks" if index == 25 else "content"
            archetype = "title" if index == 1 else "thanks" if index == 25 else (
                "process" if index == 3 else "single_focus"
            )
            bullets = (
                [f"Yo‘nalish {n} — Biznes rejaning {n}-yo‘nalishi bo‘yicha aniq tahlil va amaliy natija."
                 for n in range(1, 6)]
                if index == 3 else
                ([] if role in {"title", "thanks"} else [
                    f"{index}-slaydning {n}-muhim fikri — O‘zbekistondagi biznes loyihasi uchun {n}-amaliy tavsiya."
                    for n in range(1, 4)
                ])
            )
            slides.append({
                "role": role,
                "selected_archetype": archetype,
                "theme_id": "horizon",
                "title": "Biznes reja" if index == 1 else (
                    "E’tiboringiz uchun rahmat!" if index == 25 else f"Biznes reja — {index}-bo‘lim"
                ),
                "body": "Loyiha maqsadi, bozor tahlili va moliyaviy barqarorlik bo‘yicha yakuniy xulosa.",
                "subtitle": "25 slaydli biznes reja taqdimoti",
                "bullets": bullets,
                "layout_plan": {"selected_archetype": archetype},
            })

        payload = build_editable_pptx(slides, "horizon", "Biznes reja")
        presentation = Presentation(io.BytesIO(payload))
        self.assertEqual(len(presentation.slides), 25)
        all_text = [
            shape.text
            for slide in presentation.slides
            for shape in slide.shapes
            if getattr(shape, "has_text_frame", False) and shape.text.strip()
        ]
        normalized = "\\n".join(all_text).casefold()
        for stale in (
            "kathmandu", "npr 28.5m", "anantarealty", "execute nda",
            "hello@horizonheightsite.com", "baluwatar", "infinity rooftop pool",
            "luxury residential apartments", "1,250 sq ft", "next steps",
        ):
            self.assertNotIn(stale, normalized, f"Imported demo text survived: {stale}")

        card_texts = [
            shape.text.strip()
            for shape in presentation.slides[2].shapes
            if getattr(shape, "has_text_frame", False) and shape.text.strip()
        ]
        headings = [value for value in card_texts if value.startswith("Yo‘nalish ")]
        self.assertEqual(len(headings), 5)
        self.assertEqual(len(set(headings)), 5)
        self.assertIn("E’tiboringiz uchun rahmat!", all_text)
        self.assertTrue(any("Biznes reja" in value for value in all_text))
        self.assertTrue(any("Yakuniy xulosa" in value for value in all_text))


if __name__ == "__main__":
    unittest.main()
