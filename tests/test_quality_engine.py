import unittest

from pptx import Presentation
from pptx.util import Inches, Pt

from quality_engine import apply_quality_pass, estimate_word_capacity


class QualityEngineTests(unittest.TestCase):
    def test_long_text_is_shrunk_to_fit(self):
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        shape = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(2.0), Inches(0.55))
        paragraph = shape.text_frame.paragraphs[0]
        run = paragraph.add_run()
        run.text = "Bu juda uzun matn bo‘lib, kichik matn blokiga joylashtirilishi kerak."
        run.font.size = Pt(24)

        report = apply_quality_pass(presentation)

        self.assertEqual(report["text_shapes_checked"], 1)
        self.assertEqual(report["text_shapes_adjusted"], 1)
        self.assertLess(shape.text_frame.paragraphs[0].runs[0].font.size.pt, 24)

    def test_empty_text_is_ignored(self):
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        slide.shapes.add_textbox(Inches(1), Inches(1), Inches(2), Inches(1))

        report = apply_quality_pass(presentation)

        self.assertEqual(report["text_shapes_checked"], 0)


    def test_word_capacity_respects_box_size(self):
        small = estimate_word_capacity(2.0, 0.7, 18)
        large = estimate_word_capacity(6.0, 2.5, 18)
        self.assertGreaterEqual(small, 4)
        self.assertLess(small, large)
        self.assertLessEqual(large, 70)

    def test_out_of_bounds_shape_is_reported(self):
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        slide.shapes.add_textbox(
            presentation.slide_width - Inches(0.5), Inches(1), Inches(1), Inches(1)
        )

        report = apply_quality_pass(presentation)

        self.assertEqual(report["out_of_bounds_shapes"], 1)
        self.assertTrue(any("chegarasidan" in item for item in report["warnings"]))


if __name__ == "__main__":
    unittest.main()
