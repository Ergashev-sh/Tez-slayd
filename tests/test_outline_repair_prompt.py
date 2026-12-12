"""Tests for bounded Gemini outline repair prompts."""
import json
import unittest
from unittest.mock import AsyncMock, patch

from main_bot import (
    _OUTLINE_PROMPT,
    _build_outline_repair_prompt,
    generate_outline,
)
from quality_engine import assess_slide_content, repair_prompt


class OutlineRepairPromptTests(unittest.TestCase):
    def test_repair_prompt_preserves_original_constraints_and_explains_failure(self):
        base = _OUTLINE_PROMPT.format(topic="Raqamli iqtisodiyot", slide_count=15)
        prompt = _build_outline_repair_prompt(
            base, "slides[3].visual_data chart uchun noto'g'ri"
        )
        self.assertIn("Raqamli iqtisodiyot", prompt)
        self.assertIn("15 ta slayd", prompt)
        self.assertIn("Foydalanilgan manbalar", prompt)
        self.assertIn("validatsiyadan o'tmadi", prompt)
        # The sentence begins with an uppercase "Faqat"; compare case-insensitively.
        self.assertIn("faqat to'liq", prompt.casefold())

    def test_repair_prompt_preserves_numeric_range_dash(self):
        base = _OUTLINE_PROMPT.format(topic="Vizual tahlil", slide_count=10)
        prompt = _build_outline_repair_prompt(
            base, "AI kontent kontrakti buzildi: 4-slaydda vizual tuzilma uchun 1–3 ta bullet bo‘lishi kerak."
        )
        self.assertIn("1-3 ta bullet", prompt)
        self.assertNotIn("13 ta bullet", prompt)
        self.assertIn("1-3 ta bullet", prompt)
        self.assertIn("slides massivida AYNAN 10 ta obyekt bo‘lishi SHART (na kam, na ko‘p)", prompt)
        self.assertIn("E’tiboringiz", _build_outline_repair_prompt(base, "E’tiboringiz uchun rahmat slaydi qisqa"))


    def test_repair_prompt_does_not_echo_previous_untrusted_json(self):
        base = _OUTLINE_PROMPT.format(topic="Xavfsizlik", slide_count=10)
        prompt = _build_outline_repair_prompt(
            base, "invalid payload: {\"slides\": [\"<script>\"]}"
        )
        self.assertNotIn("<script>", prompt)
        self.assertIn("invalid payload", prompt)



    def test_capacity_overflow_repair_prompt_requires_concise_reduction(self):
        prompt = repair_prompt(
            "Axborot tizimlari",
            issues=["4-slayd matni sig'imdan oshdi: 90/65 so'z (capacity_ratio=1.38)"],
        )
        self.assertIn("SIG'IM OSHGAN", prompt)
        self.assertIn("matnni qisqartir", prompt)
        self.assertIn("1.25 capacity_ratio", prompt)


    def test_capacity_ratio_above_threshold_is_a_repair_issue(self):
        report = assess_slide_content([{
            "title": "Sig'im sinovi",
            "bullets": [" ".join(["mazmun"] * 60)],
            "max_words": 40,
            "overflow_policy": "reject",
        }])
        self.assertTrue(report["needs_repair"])
        self.assertTrue(report["slides"][0]["over_capacity"])
        self.assertGreater(report["slides"][0]["capacity_ratio"], 1.25)

    def test_report_policy_is_not_treated_as_quality_pass(self):
        report = assess_slide_content([{
            "title": "Report sinovi",
            "bullets": [" ".join(["mazmun"] * 30)],
            "max_words": 40,
            "overflow_policy": "report",
        }])
        self.assertTrue(report["needs_repair"])

class GenerateOutlineFallbackTests(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def _valid_outline_json():
        slides = []
        for number in range(1, 11):
            if number == 1:
                slides.append({
                    "title": "Sun’iy intellekt asoslari",
                    "bullets": ["Talabalar uchun taqdimot"],
                    "speaker_note": "Kirish",
                })
            elif number == 10:
                slides.append({
                    "title": "E’tiboringiz uchun rahmat!",
                    "bullets": [],
                    "speaker_note": "",
                })
            else:
                slides.append({
                    "title": f"{number}-slayd mavzusi",
                    "bullets": [
                        "Birinchi mazmunli fikr",
                        "Ikkinchi mazmunli fikr",
                        "Uchinchi mazmunli fikr",
                    ],
                    "speaker_note": "Taqdimotchi uchun izoh",
                })
        return json.dumps({"slides": slides}, ensure_ascii=False)

    async def test_returns_first_valid_outline_when_quality_repair_provider_fails(self):
        with (
            patch("main_bot.GeminiProvider") as provider_class,
            patch("main_bot.assess_slide_content", return_value={
                "needs_repair": True,
                "issues": ["2-slayd juda qisqa"],
            }),
        ):
            provider = provider_class.return_value
            provider.generate_json = AsyncMock(
                side_effect=[self._valid_outline_json(), RuntimeError("repair provider failed")]
            )
            outline = await generate_outline("Sun’iy intellekt", 10)

        self.assertEqual(outline.slide_count, 10)
        self.assertEqual(outline.slides[0].title, "Sun’iy intellekt asoslari")

    async def test_returns_first_valid_outline_when_repair_outline_is_invalid(self):
        with (
            patch("main_bot.GeminiProvider") as provider_class,
            patch("main_bot.assess_slide_content", return_value={
                "needs_repair": True,
                "issues": ["2-slayd juda qisqa"],
            }),
        ):
            provider = provider_class.return_value
            provider.generate_json = AsyncMock(
                side_effect=[self._valid_outline_json(), json.dumps({"slides": []})]
            )
            outline = await generate_outline("Sun’iy intellekt", 10)

        self.assertEqual(outline.slide_count, 10)
        self.assertEqual(outline.slides[0].title, "Sun’iy intellekt asoslari")


if __name__ == "__main__":
    unittest.main()
