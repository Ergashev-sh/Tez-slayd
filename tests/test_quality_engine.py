import unittest

from pptx import Presentation
from pptx.util import Inches, Pt

from quality_engine import analyze_design_consistency, apply_quality_pass, estimate_word_capacity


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

    def test_design_audit_reports_typography_and_colors_without_mutating(self):
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])

        title = slide.shapes.add_textbox(Inches(1), Inches(0.3), Inches(8), Inches(0.6))
        title_run = title.text_frame.paragraphs[0].add_run()
        title_run.text = "Taqdimot sarlavhasi"
        title_run.font.name = "Arial"
        title_run.font.size = Pt(28)
        title_run.font.color.rgb = __import__("pptx").dml.color.RGBColor(20, 40, 60)

        body = slide.shapes.add_textbox(Inches(1), Inches(2), Inches(8), Inches(2))
        body_run = body.text_frame.paragraphs[0].add_run()
        body_run.text = "Asosiy matn mazmuni"
        body_run.font.name = "Arial"
        body_run.font.size = Pt(16)
        body_run.font.color.rgb = __import__("pptx").dml.color.RGBColor(40, 60, 80)

        report = apply_quality_pass(presentation)
        design = report["design_consistency"]

        self.assertEqual(design["font_families"], ["Arial"])
        self.assertEqual(design["font_size_levels"], [16.0, 28.0])
        self.assertTrue(design["typographic_hierarchy_ok"])
        self.assertEqual(len(design["explicit_text_colors"]), 2)
        self.assertEqual(title_run.font.size.pt, 28)
        self.assertEqual(body_run.font.size.pt, 16)

    def test_design_audit_flags_excessive_font_families_and_sizes(self):
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        shape = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(3))
        text_frame = shape.text_frame
        entries = [
            ("Arial", 10), ("Calibri", 12), ("Verdana", 14),
            ("Tahoma", 16), ("Georgia", 18), ("Times New Roman", 20),
        ]
        for index, (family, size) in enumerate(entries):
            paragraph = text_frame.paragraphs[0] if index == 0 else text_frame.add_paragraph()
            run = paragraph.add_run()
            run.text = f"Matn {index}"
            run.font.name = family
            run.font.size = Pt(size)

        design = analyze_design_consistency(presentation)
        self.assertGreater(len(design["warnings"]), 0)
        self.assertGreater(len(design["font_families"]), 2)
        self.assertEqual(len(design["font_size_levels"]), 6)


if __name__ == "__main__":
    unittest.main()
