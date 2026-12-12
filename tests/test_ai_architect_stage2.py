"""Stage 2 AI architect schema and repetition tests."""
import unittest

from pydantic import ValidationError

from services.ai_architect import (
    AIArchitect,
    PresentationOutline,
    prevent_layout_repetition,
    validate_outline,
    validate_slide_payload,
)


class FakeProvider:
    def __init__(self, responses):
        self.responses = list(responses)
        self.prompts = []

    async def generate_json(self, prompt, *, max_output_tokens=8192):
        self.prompts.append((prompt, max_output_tokens))
        return self.responses.pop(0)


class AIArchitectStage2Tests(unittest.IsolatedAsyncioTestCase):
    def test_validate_outline_requires_exact_slide_count(self):
        with self.assertRaises(ValidationError):
            validate_outline({
                "topic": "AI",
                "slide_count": 10,
                "slides": [{"title": "AI", "purpose": "Kiruvchi", "layout_type": "cover"}],
            })

    def test_cover_character_limits_are_enforced(self):
        with self.assertRaises(ValidationError):
            validate_slide_payload({
                "layout_type": "cover",
                "title": "x" * 56,
                "subtitle": "Qisqa",
                "tag": "Tag",
                "image_query": "artificial intelligence",
            })

    def test_bento_three_requires_exact_card_count(self):
        with self.assertRaises(ValidationError):
            validate_slide_payload({
                "layout_type": "bento_3",
                "title": "Xaritalash",
                "cards": [
                    {"icon": "sparkles", "card_title": "Bir", "card_text": "Matn"},
                    {"icon": "cpu", "card_title": "Ikki", "card_text": "Matn"},
                ],
            })

    def test_split_image_rejects_long_highlight(self):
        with self.assertRaises(ValidationError):
            validate_slide_payload({
                "layout_type": "split_image",
                "title": "AI",
                "body": "Tushuntirish",
                "highlights": ["x" * 46],
                "image_position": "left",
                "image_query": "artificial intelligence",
            })

    def test_layout_repetition_is_replaced(self):
        slides = [
            {"layout_type": "bento_3", "title": "A"},
            {"layout_type": "bento_3", "title": "B"},
            {"layout_type": "cover", "title": "C"},
        ]
        result = prevent_layout_repetition(slides)
        self.assertNotEqual(result[0]["layout_type"], result[1]["layout_type"])
        self.assertEqual(slides[1]["layout_type"], "bento_3")

    async def test_two_stage_architect_parses_and_validates_content(self):
        provider = FakeProvider([
            '{"topic":"AI","slide_count":10,"slides":['
            + ",".join(
                '{"title":"Slayd %d","purpose":"Maqsad","layout_type":"cover"}' % i
                for i in range(10)
            ) + "]}",
            '{"slides":[]}',
        ])
        architect = AIArchitect(provider)
        outline = await architect.generate_outline("AI", 10)
        self.assertEqual(outline.slide_count, 10)
        self.assertEqual(len(outline.slides), 10)
        self.assertEqual(len(provider.prompts), 1)


if __name__ == "__main__":
    unittest.main()
