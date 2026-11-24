"""Tests for Uzbek translation of editable PowerPoint template text."""

import json
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from pptx import Presentation
from pptx.util import Inches

import presentation


class TemplateLocalizationTests(unittest.TestCase):
    def test_translates_editable_text_and_preserves_template_markers(self):
        source = Presentation()
        slide = source.slides.add_slide(source.slide_layouts[6])
        text_shape = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(1))
        text_shape.text_frame.text = "Hello world"
        marker_shape = slide.shapes.add_textbox(Inches(1), Inches(2), Inches(5), Inches(1))
        marker_shape.text_frame.text = "{{MAVZU}}"
        source_bytes = BytesIO()
        source.save(source_bytes)

        response = SimpleNamespace(text=json.dumps({
            "translations": [{
                "id": f"s1_sh{text_shape.shape_id}_p0",
                "text": "Salom dunyo",
            }]
        }, ensure_ascii=False))

        with patch.object(presentation, "generate_content_with_retry", return_value=response):
            localized = presentation.translate_template_to_uzbek("test-api-key", source_bytes.getvalue())

        result = Presentation(BytesIO(localized))
        texts = [shape.text for shape in result.slides[0].shapes if getattr(shape, "has_text_frame", False)]
        self.assertIn("Salom dunyo", texts)
        self.assertIn("{{MAVZU}}", texts)

    def test_rejects_incomplete_translation_instead_of_saving_partial_template(self):
        source = Presentation()
        slide = source.slides.add_slide(source.slide_layouts[6])
        slide.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(1)).text_frame.text = "First phrase"
        slide.shapes.add_textbox(Inches(1), Inches(2), Inches(5), Inches(1)).text_frame.text = "Second phrase"
        source_bytes = BytesIO()
        source.save(source_bytes)

        response = SimpleNamespace(text=json.dumps({"translations": []}))
        with patch.object(presentation, "generate_content_with_retry", return_value=response):
            with self.assertRaisesRegex(ValueError, "tarjimasi to‘liq emas"):
                presentation.translate_template_to_uzbek("test-api-key", source_bytes.getvalue())


if __name__ == "__main__":
    unittest.main()
