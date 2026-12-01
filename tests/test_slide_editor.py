"""Regression tests for the non-destructive online PowerPoint editor."""
import unittest
import zipfile
from io import BytesIO

from pptx import Presentation
from pptx.util import Inches

from slide_editor import (
    SlideEditorError,
    apply_presentation_edits,
    inspect_presentation,
)


def sample_deck() -> bytes:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    layout = prs.slide_layouts[5]  # title only
    for index in range(1, 11):
        title = f"{index}-slayd"
        slide = prs.slides.add_slide(layout)
        slide.shapes.title.text = title
        box = slide.shapes.add_textbox(Inches(1), Inches(2), Inches(8), Inches(1))
        box.text_frame.text = "Asosiy matn"
    stream = BytesIO()
    prs.save(stream)
    return stream.getvalue()


class SlideEditorTests(unittest.TestCase):
    def test_inspect_returns_16_by_9_slides_and_editable_text(self):
        result = inspect_presentation(sample_deck())
        self.assertEqual(result["slide_count"], 10)
        self.assertEqual(result["aspect_ratio"], 1.7777)
        self.assertTrue(any(shape["editable"] for shape in result["slides"][0]["shapes"]))

    def test_text_update_preserves_shape_geometry(self):
        source = sample_deck()
        before = inspect_presentation(source)
        target = next(shape for shape in before["slides"][0]["shapes"] if shape["text"] == "Asosiy matn")
        updated = apply_presentation_edits(source, {
            "text_updates": [{
                "slide_index": 0,
                "shape_id": target["id"],
                "text": "Yangilangan mazmun",
            }]
        })
        after = inspect_presentation(updated)
        changed = next(shape for shape in after["slides"][0]["shapes"] if shape["id"] == target["id"])
        self.assertEqual(changed["text"], "Yangilangan mazmun")
        self.assertEqual(
            (changed["left"], changed["top"], changed["width"], changed["height"]),
            (target["left"], target["top"], target["width"], target["height"]),
        )

    def test_slide_reordering_preserves_slide_contents(self):
        updated = apply_presentation_edits(sample_deck(), {"slide_order": [2, 0, 1, 3, 4, 5, 6, 7, 8, 9]})
        result = inspect_presentation(updated)
        titles = [
            next(shape["text"] for shape in slide["shapes"] if shape["text"].endswith("slayd"))
            for slide in result["slides"]
        ]
        self.assertEqual(titles[:3], ["3-slayd", "1-slayd", "2-slayd"])

    def test_slide_delete_and_add(self):
        updated = apply_presentation_edits(sample_deck(), {
            "delete_slide_indices": [1],
            "new_slides": [{"title": "Yangi slayd", "body": "Yangi matn"}],
        })
        result = inspect_presentation(updated)
        self.assertEqual(result["slide_count"], 10)
        with zipfile.ZipFile(BytesIO(updated)) as package:
            names = package.namelist()
            self.assertEqual(len(names), len(set(names)), "PPTX ZIP contains duplicate package entries")
        all_text = [shape["text"] for slide in result["slides"] for shape in slide["shapes"]]
        self.assertIn("Yangi slayd", all_text)
        self.assertIn("Yangi matn", all_text)
        self.assertNotIn("2-slayd", all_text)

    def test_rejects_invalid_shape_and_last_slide_deletion(self):
        source = sample_deck()
        with self.assertRaises(SlideEditorError):
            apply_presentation_edits(source, {
                "text_updates": [{"slide_index": 0, "shape_id": 99999, "text": "X"}]
            })
        with self.assertRaises(SlideEditorError):
            apply_presentation_edits(source, {"delete_slide_indices": list(range(10))})


    def test_editor_never_allows_deleting_below_ten_slides(self):
        with self.assertRaises(SlideEditorError):
            apply_presentation_edits(sample_deck(), {"delete_slide_indices": [0]})

    def test_long_existing_text_is_read_only_and_cannot_be_overwritten(self):
        prs = Presentation(BytesIO(sample_deck()))
        slide = prs.slides[0]
        shape = next(item for item in slide.shapes if item.has_text_frame and item.text == "Asosiy matn")
        shape.text_frame.text = "x" * 5001
        stream = BytesIO()
        prs.save(stream)
        source = stream.getvalue()

        info = inspect_presentation(source)
        item = next(item for item in info["slides"][0]["shapes"] if item["id"] == shape.shape_id)
        self.assertTrue(item["text_truncated"])
        self.assertFalse(item["editable"])
        with self.assertRaises(SlideEditorError):
            apply_presentation_edits(source, {"text_updates": [{
                "slide_index": 0, "shape_id": shape.shape_id, "text": "Qisqa matn",
            }]})

    def test_rejects_non_pptx_and_oversized_text(self):
        with self.assertRaises(SlideEditorError):
            inspect_presentation(b"not a pptx")
        source = sample_deck()
        info = inspect_presentation(source)
        shape = next(shape for shape in info["slides"][0]["shapes"] if shape["editable"])
        with self.assertRaises(SlideEditorError):
            apply_presentation_edits(source, {
                "text_updates": [{
                    "slide_index": 0,
                    "shape_id": shape["id"],
                    "text": "x" * 5001,
                }]
            })


if __name__ == "__main__":
    unittest.main()
