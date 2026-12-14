from __future__ import annotations

import asyncio
import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from src.services.image_fetcher import _prepare_image, _valid_query, fetch_slide_images


class PixabayImageFetcherTests(unittest.IsolatedAsyncioTestCase):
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

    async def test_pixabay_request_uses_required_query_parameters(self):
        import tempfile
        from unittest.mock import patch
        from src.services import image_fetcher

        image_buffer = io.BytesIO()
        Image.new("RGB", (640, 360), "steelblue").save(image_buffer, format="JPEG")
        image_payload = image_buffer.getvalue()
        calls = []

        class FakeResponse:
            def __init__(self, payload=None, json_data=None):
                self.content = payload or b""
                self._json = json_data or {}
            def raise_for_status(self):
                return None
            def json(self):
                return self._json

        class FakeClient:
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                return None
            async def get(self, url, params=None, **kwargs):
                calls.append((url, params))
                if url == image_fetcher.PIXABAY_SEARCH_URL:
                    return FakeResponse(json_data={"hits": [{
                        "id": 123, "largeImageURL": "https://images.example/photo.jpg",
                        "user": "test", "pageURL": "https://pixabay.com/photos/example",
                    }]})
                return FakeResponse(payload=image_payload)

        with patch.object(image_fetcher.httpx, "AsyncClient", return_value=FakeClient()):
            images, temp_dir = await fetch_slide_images(
                [type("Slide", (), {"image_query": "solar panels energy"})()],
                "pixabay-test-key", "pixabay-query-test",
            )
        try:
            self.assertIn(0, images)
            self.assertEqual(calls[0][0], image_fetcher.PIXABAY_SEARCH_URL)
            self.assertEqual(calls[0][1], {
                "key": "pixabay-test-key", "q": "solar panels energy",
                "image_type": "photo", "orientation": "horizontal", "per_page": 3,
            })
        finally:
            temp_dir.cleanup()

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
