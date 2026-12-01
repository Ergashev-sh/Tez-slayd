import io
import json
import unittest
from unittest.mock import patch

from PIL import Image

from licensed_image_provider import search_pexels_image


def sample_png():
    output = io.BytesIO()
    Image.effect_noise((640, 480), 70).convert("RGB").save(output, format="PNG")
    return output.getvalue()


class FakeResponse:
    def __init__(self, data, url, content_type):
        self.data = data
        self.url = url
        self.headers = {"Content-Type": content_type}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        return self.data[:limit]

    def getcode(self):
        return 200

    def geturl(self):
        return self.url


class LicensedImageProviderTests(unittest.TestCase):
    def test_pexels_image_is_validated_and_returns_attribution(self):
        search_payload = {
            "photos": [{
                "src": {"large": "https://images.pexels.com/photos/123/photo.jpeg"},
                "photographer": "Example Photographer",
                "photographer_url": "https://www.pexels.com/@example",
                "url": "https://www.pexels.com/photo/example-123/",
            }]
        }
        responses = [
            FakeResponse(json.dumps(search_payload).encode(), "https://api.pexels.com/v1/search", "application/json"),
            FakeResponse(sample_png(), "https://images.pexels.com/photos/123/photo.jpeg", "image/png"),
        ]
        with patch("licensed_image_provider.urlopen", side_effect=responses):
            result = search_pexels_image("test-api-key", "university ecology")

        self.assertIsNotNone(result)
        self.assertEqual(result.photographer, "Example Photographer")
        self.assertIn("pexels.com/photo/example-123", result.source_url)
        with Image.open(io.BytesIO(result.image_bytes)) as image:
            self.assertEqual(image.format, "JPEG")

    def test_pexels_rejects_unapproved_image_host(self):
        search_payload = {
            "photos": [{
                "src": {"large": "https://evil.example/image.jpg"},
                "photographer": "Unknown",
            }]
        }
        response = FakeResponse(
            json.dumps(search_payload).encode(),
            "https://api.pexels.com/v1/search",
            "application/json",
        )
        with patch("licensed_image_provider.urlopen", return_value=response) as opener:
            result = search_pexels_image("test-api-key", "ecology")
        self.assertIsNone(result)
        opener.assert_called_once()

    def test_pexels_provider_is_disabled_without_api_key(self):
        self.assertIsNone(search_pexels_image("", "ecology"))


if __name__ == "__main__":
    unittest.main()
