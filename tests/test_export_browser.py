"""Integration tests for native editable PowerPoint export."""
import asyncio
import io
import unittest
from types import SimpleNamespace

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import MSO_AUTO_SIZE

from src.export.browser import export_deck


class EditablePowerPointExportTests(unittest.TestCase):
    def _outline(self):
        slides = [
            SimpleNamespace(
                title=f"Slayd {index}",
                bullets=["Birinchi asosiy fikr", "Ikkinchi asosiy fikr"],
                visual_type="content",
                rows=[],
                comparison_sides=[],
                steps=[],
                values=[],
                quote="",
                attribution="",
                image_alt="",
            )
            for index in range(1, 11)
        ]
        slides[3].visual_type = "table"
        slides[3].rows = [
            ["Ko'rsatkich", "Qiymat"],
            ["A", "10"],
            ["B", "20"],
        ]
        slides[4].visual_type = "chart"
        slides[4].values = [
            {"label": "A", "value": 10},
            {"label": "B", "value": 20},
        ]
        slides[5].visual_type = "comparison"
        slides[5].comparison_sides = [
            {"title": "Birinchi", "bullets": ["Afzallik 1", "Afzallik 2"]},
            {"title": "Ikkinchi", "bullets": ["Afzallik 3", "Afzallik 4"]},
        ]
        return SimpleNamespace(
            topic="Tahrirlash mumkin bo'lgan taqdimot",
            slide_count=10,
            slides=slides,
        )

    def test_exports_ten_slide_native_editable_pptx_without_pdf(self):
        deck = asyncio.run(export_deck(self._outline(), "academic-blue"))
        self.assertEqual(deck.slide_count, 10)
        self.assertEqual(deck.theme, "academic-blue")
        self.assertTrue(deck.pptx.startswith(b"PK"))

        presentation = Presentation(io.BytesIO(deck.pptx))
        self.assertEqual(len(presentation.slides), 10)

        first_slide_text = " ".join(
            shape.text for shape in presentation.slides[0].shapes if shape.has_text_frame
        )
        self.assertIn("Slayd 1", first_slide_text)
        self.assertIn("Tahrirlash mumkin", first_slide_text)
        for slide in presentation.slides:
            for shape in slide.shapes:
                if shape.has_text_frame and shape.text_frame.text.strip():
                    self.assertEqual(
                        shape.text_frame.auto_size,
                        MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE,
                    )

        content_slide_text = " ".join(
            shape.text for shape in presentation.slides[6].shapes if shape.has_text_frame
        )
        self.assertIn("Birinchi asosiy fikr", content_slide_text)

        picture_shapes = [
            shape for slide in presentation.slides for shape in slide.shapes
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE
        ]
        self.assertEqual(picture_shapes, [])

    def test_table_is_a_native_editable_powerpoint_table(self):
        deck = asyncio.run(export_deck(self._outline(), "business-pro"))
        presentation = Presentation(io.BytesIO(deck.pptx))
        table_slide = presentation.slides[3]
        tables = [shape.table for shape in table_slide.shapes if shape.has_table]
        self.assertEqual(len(tables), 1)
        self.assertEqual(tables[0].cell(1, 0).text, "A")
        self.assertEqual(tables[0].cell(2, 1).text, "20")
        self.assertEqual(
            tables[0].cell(1, 0).text_frame.auto_size,
            MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE,
        )

    def test_chart_and_comparison_are_editable_shapes_and_text(self):
        deck = asyncio.run(export_deck(self._outline(), "royal-indigo"))
        presentation = Presentation(io.BytesIO(deck.pptx))

        chart_slide = presentation.slides[4]
        chart_text = " ".join(
            shape.text for shape in chart_slide.shapes if shape.has_text_frame
        )
        self.assertIn("A", chart_text)
        self.assertIn("20", chart_text)
        self.assertGreaterEqual(len(chart_slide.shapes), 8)

        comparison_slide = presentation.slides[5]
        comparison_text = " ".join(
            shape.text for shape in comparison_slide.shapes if shape.has_text_frame
        )
        self.assertIn("Birinchi", comparison_text)
        self.assertIn("Ikkinchi", comparison_text)


if __name__ == "__main__":
    unittest.main()
