import unittest
from io import BytesIO

from pptx import Presentation
from pptx.util import Inches

from pptx_validator import validate_pptx_bytes


class PowerPointValidationTests(unittest.TestCase):
    def make_pptx(self, slide_count=2, text="Tekshiruv"):
        presentation = Presentation()
        for _ in range(slide_count):
            slide = presentation.slides.add_slide(presentation.slide_layouts[6])
            box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(1))
            box.text = text
        output = BytesIO()
        presentation.save(output)
        return output.getvalue()

    def test_valid_pptx_passes(self):
        report = validate_pptx_bytes(self.make_pptx(), expected_slide_count=2)
        self.assertTrue(report["valid"])
        self.assertEqual(report["slide_count"], 2)
        self.assertEqual(report["unresolved_markers"], 0)

    def test_corrupt_zip_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "ZIP/PPTX"):
            validate_pptx_bytes(b"not a powerpoint file" * 20)

    def test_wrong_slide_count_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Slaydlar soni mos emas"):
            validate_pptx_bytes(self.make_pptx(1), expected_slide_count=2)

    def test_unresolved_template_marker_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "almashtirilmagan belgilar"):
            validate_pptx_bytes(self.make_pptx(1, "{{MAVZU}}"), expected_slide_count=1)

    def test_empty_payload_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "bo‘sh"):
            validate_pptx_bytes(b"")


if __name__ == "__main__":
    unittest.main()
