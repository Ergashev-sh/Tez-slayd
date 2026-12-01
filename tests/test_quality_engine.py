import unittest
from io import BytesIO

from pptx import Presentation
from pptx.util import Inches, Pt

from quality_engine import (
    analyze_design_consistency, analyze_presentation_quality, apply_quality_pass,
    estimate_word_capacity, finalize_pptx_quality,
)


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


    def test_audit_reports_slide_density_and_empty_slides(self):
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(2), Inches(0.55))
        box.text = " ".join(["Mazmun"] * 120)
        presentation.slides.add_slide(presentation.slide_layouts[6])

        report = analyze_presentation_quality(presentation)

        codes = {item["code"] for item in report["issues"]}
        self.assertIn("text_density", codes)
        self.assertIn("dense_slide", codes)
        self.assertIn("empty_slide", codes)
        self.assertEqual(report["slide_count"], 2)
        self.assertTrue(report["ready_for_delivery"])

    def test_audit_detects_near_total_text_box_collision(self):
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        first = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(3), Inches(1))
        first.text = "Birinchi matn bloki"
        second = slide.shapes.add_textbox(Inches(1.1), Inches(1.05), Inches(3), Inches(1))
        second.text = "Ikkinchi matn bloki"

        report = analyze_presentation_quality(presentation)

        self.assertIn("text_overlap", {item["code"] for item in report["issues"]})

    def test_layout_plan_mismatch_is_a_critical_issue(self):
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        slide.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1)).text = "Mavzu mazmuni"

        report = analyze_presentation_quality(
            presentation,
            layout_plan={"plans": [{"output_slide": 2}]},
        )

        self.assertEqual(report["critical_issues"], 1)
        self.assertFalse(report["ready_for_delivery"])
        self.assertIn("layout_plan_order", {item["code"] for item in report["issues"]})

    def test_finalizer_returns_valid_pptx_and_quality_report(self):
        presentation = Presentation()
        for index in range(2):
            slide = presentation.slides.add_slide(presentation.slide_layouts[6])
            box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(1))
            box.text = f"{index + 1}-slayd mazmuni va tushuntiruvchi matn."
        source = BytesIO()
        presentation.save(source)
        plan = {"plans": [
            {"output_slide": 1, "semantic_role": "introduction"},
            {"output_slide": 2, "semantic_role": "content"},
        ]}

        finalized, report = finalize_pptx_quality(
            source.getvalue(), expected_slide_count=2, layout_plan=plan
        )

        self.assertGreater(len(finalized), 128)
        self.assertTrue(report["structure"]["valid"])
        self.assertTrue(report["ready_for_delivery"])
        self.assertEqual(report["audit"]["slide_count"], 2)
        self.assertEqual(report["audit"]["grade"], "A")

    def test_finalizer_rejects_wrong_expected_slide_count(self):
        presentation = Presentation()
        presentation.slides.add_slide(presentation.slide_layouts[6])
        source = BytesIO()
        presentation.save(source)

        with self.assertRaisesRegex(ValueError, "Slaydlar soni mos emas"):
            finalize_pptx_quality(source.getvalue(), expected_slide_count=2)


    def test_audit_reports_out_of_bounds_objects_without_mutating_them(self):
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        shape = slide.shapes.add_textbox(
            presentation.slide_width - Inches(0.25), Inches(1), Inches(1), Inches(0.5)
        )
        shape.text = "Chegaradan tashqaridagi obyekt"

        report = analyze_presentation_quality(presentation)

        self.assertIn("out_of_bounds", {item["code"] for item in report["issues"]})
        self.assertGreater(shape.left + shape.width, presentation.slide_width)

    def test_finalizer_blocks_critical_layout_plan_mismatch(self):
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        slide.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1)).text = "Mazmun"
        source = BytesIO()
        presentation.save(source)

        with self.assertRaisesRegex(ValueError, "kritik xato"):
            finalize_pptx_quality(
                source.getvalue(),
                expected_slide_count=1,
                layout_plan={"plans": [{"output_slide": 2}]},
            )


if __name__ == "__main__":
    unittest.main()
