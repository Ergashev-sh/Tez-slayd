"""End-to-end HTML/CSS → PDF/PPTX export test with headless Chromium."""
import asyncio
import io
import unittest
import zipfile
from types import SimpleNamespace

from pypdf import PdfReader

from src.export.browser import export_deck


class BrowserExportTests(unittest.TestCase):
    def test_exports_matching_ten_slide_pdf_and_pptx(self):
        slides = [
            SimpleNamespace(title=f"Slayd {index}", bullets=["Birinchi asosiy fikr", "Ikkinchi asosiy fikr"])
            for index in range(1, 11)
        ]
        outline = SimpleNamespace(
            topic="Chromium eksport sinovi",
            slide_count=10,
            slides=slides,
        )
        deck = asyncio.run(export_deck(outline, "academic-blue"))
        self.assertEqual(deck.slide_count, 10)
        self.assertTrue(deck.pdf.startswith(b"%PDF-"))
        self.assertEqual(len(PdfReader(io.BytesIO(deck.pdf)).pages), 10)
        with zipfile.ZipFile(io.BytesIO(deck.pptx)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(
                len([name for name in archive.namelist()
                     if name.startswith("ppt/slides/slide") and name.endswith(".xml")]),
                10,
            )


if __name__ == "__main__":
    unittest.main()
