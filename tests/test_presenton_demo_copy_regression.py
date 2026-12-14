from __future__ import annotations

import io
import unittest
import zipfile
from unittest.mock import patch

from src.export.pptx_native import build_editable_pptx
from src.export.presenton_layout_renderer import render_slide


class PresentonDemoCopyRegressionTests(unittest.TestCase):
    @staticmethod
    def _template():
        samples = [
            ("title", "Product Overview"),
            ("prepared_for", "John Doe"),
            ("author_initials", "JD"),
            ("date", "December 2025"),
            ("subtitle", "Solutions"),
            ("text_5", "Table of Contents"),
        ]
        elements = []
        for index, (name, sample) in enumerate(samples):
            elements.append({
                "type": "text",
                "name": name,
                "text": sample,
                "position": {"x": 50, "y": 35 + index * 95},
                "size": {"width": 1100, "height": 70},
                "font": {"family": "Aptos", "size": 24, "color": "#111111"},
            })
        return {
            "theme": {"colors": {"background": "#FFFFFF", "background_text": "#111111"}},
            "layouts": [{
                "id": "Solutions",
                "description": "generic content layout",
                "components": [{"elements": elements}],
            }],
        }

    def test_export_contains_no_presenton_sample_copy_and_keeps_gemini_text(self):
        template = self._template()
        slides = []
        for index in range(10):
            slides.append({
                "role": "title" if index == 0 else "content",
                "title": "O‘zbekcha taqdimot sarlavhasi" if index == 0 else f"O‘zbekcha mavzu {index}",
                "subtitle": "Gemini yaratgan o‘zbekcha izoh",
                "body": "Mazmunli o‘zbekcha matn.",
                "bullets": ["Birinchi muhim fikr", "Ikkinchi muhim fikr"],
            })
        with patch("src.export.pptx_native._resolve_presenton_template", return_value=template):
            payload = build_editable_pptx(slides, "academic-blue", "O‘zbekcha taqdimot")
        forbidden = ("John Doe", "JD", "Product Overview", "Solutions", "December 2025", "Table of Contents")
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            slide_xml = "\n".join(
                archive.read(name).decode("utf-8")
                for name in archive.namelist()
                if name.startswith("ppt/slides/slide") and name.endswith(".xml")
            )
        for phrase in forbidden:
            self.assertNotIn(phrase.casefold(), slide_xml.casefold())
        self.assertIn("O‘zbekcha taqdimot sarlavhasi", slide_xml)
        self.assertIn("Gemini yaratgan o‘zbekcha izoh", slide_xml)

    def test_layout_rotation_uses_multiple_layouts_without_adjacent_repeats(self):
        template = self._template()
        template["layouts"] = [
            {"id": f"Solutions {index}", "description": "generic content layout",
             "components": [{"elements": [{
                 "type": "title", "name": "title",
                 "position": {"x": 30, "y": 30}, "size": {"width": 1100, "height": 100},
                 "style": {"font_size": 30},
             }]}]}
            for index in range(7)
        ]
        from pptx import Presentation
        presentation = Presentation()
        presentation.slide_width = 13_333_333
        presentation.slide_height = 7_500_000
        used = set()
        previous = None
        selected = []
        for index in range(1, 8):
            slide = presentation.slides.add_slide(presentation.slide_layouts[6])
            previous = render_slide(
                slide,
                {"role": "content", "title": f"Slayd {index}", "bullets": []},
                index, 10, "test-theme", template, "Sinov", None, used, previous,
            )
            selected.append(previous)
        self.assertGreaterEqual(len(set(selected)), 5)
        self.assertTrue(all(left != right for left, right in zip(selected, selected[1:])))


if __name__ == "__main__":
    unittest.main()
