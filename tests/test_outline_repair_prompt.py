"""Tests for bounded Gemini outline repair prompts."""
import unittest

from main_bot import _OUTLINE_PROMPT, _build_outline_repair_prompt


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

    def test_repair_prompt_does_not_echo_previous_untrusted_json(self):
        base = _OUTLINE_PROMPT.format(topic="Xavfsizlik", slide_count=10)
        prompt = _build_outline_repair_prompt(
            base, "invalid payload: {\"slides\": [\"<script>\"]}"
        )
        self.assertNotIn("<script>", prompt)
        self.assertIn("invalid payload", prompt)


if __name__ == "__main__":
    unittest.main()
