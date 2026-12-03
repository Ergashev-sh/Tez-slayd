"""Tests for semantic conversion before browser-based exports."""
import unittest
from types import SimpleNamespace

from src.export.browser import outline_to_render_slides


def make_outline(count=10):
    slides = [
        SimpleNamespace(title=f"Slayd {i}", bullets=["Mazmuniy fikr", "Ikkinchi fikr"])
        for i in range(count)
    ]
    return SimpleNamespace(topic="Sinov mavzusi", slide_count=count, slides=slides)


class ExportPayloadTests(unittest.TestCase):
    def test_converts_cover_conclusion_and_thanks_roles(self):
        slides = outline_to_render_slides(make_outline())
        self.assertEqual(len(slides), 10)
        self.assertEqual(slides[0]["role"], "title")
        self.assertEqual(slides[-2]["role"], "conclusion")
        self.assertEqual(slides[-1]["role"], "thanks")
        self.assertEqual(slides[0]["subtitle"], "Sinov mavzusi")

    def test_rejects_incomplete_outline(self):
        outline = make_outline(10)
        outline.slides = outline.slides[:9]
        with self.assertRaises(ValueError):
            outline_to_render_slides(outline)

    def test_rejects_empty_content_slide(self):
        outline = make_outline()
        outline.slides[3].bullets = []
        with self.assertRaisesRegex(ValueError, "mazmun yetishmayapti"):
            outline_to_render_slides(outline)


if __name__ == "__main__":
    unittest.main()
