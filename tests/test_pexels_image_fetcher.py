from __future__ import annotations

import asyncio
import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from src.services.image_fetcher import _prepare_image, _valid_query, fetch_slide_images


class PexelsImageFetcherTests(unittest.IsolatedAsyncioTestCase):
    def test_query_requires_two_to_four_english_words(self):
        self.assertEqual(_valid_query("modern chemistry laboratory"), "modern chemistry laboratory")
        self.assertEqual(_valid_query("AI network"), "AI network")
        self.assertEqual(_valid_query("laboratory"), "")
        self.assertEqual(_valid_query("modern chemistry laboratory research project"), "")
        self.assertEqual(_valid_query("sun ☀️ lab"), "sun lab")

    def test_image_is_normalized_to_1200px_jpeg(self):
        source = io.BytesIO()
        Image.new("RGB", (2400, 1200), "navy").save(source, format="PNG")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "optimized.jpg"
            saved_path, data_uri = _prepare_image(source.getvalue(), path)
            self.assertEqual(saved_path, str(path))
            self.assertTrue(data_uri.startswith("data:image/jpeg;base64,"))
            with Image.open(path) as image:
                self.assertEqual(image.size, (1200, 600))
                self.assertEqual(image.format, "JPEG")

    async def test_missing_api_key_is_non_fatal_and_cleans_up(self):
        images, temp_dir = await fetch_slide_images(
            [type("Slide", (), {"image_query": "modern chemistry laboratory"})()],
            "",
            "test-order",
        )
        try:
            self.assertEqual(images, {})
            self.assertTrue(Path(temp_dir.name).is_dir())
        finally:
            temp_dir.cleanup()
        self.assertFalse(Path(temp_dir.name).exists())

    async def test_no_valid_queries_does_not_call_network(self):
        images, temp_dir = await fetch_slide_images(
            [type("Slide", (), {"image_query": "one"})()],
            "not-a-real-key",
            "test-order",
        )
        try:
            self.assertEqual(images, {})
        finally:
            temp_dir.cleanup()


if __name__ == "__main__":
    unittest.main()
