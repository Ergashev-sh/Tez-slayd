"""Regression tests for the Gemini-to-content-contract production bridge."""
import json
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from src.ai.content_contract import ContractError

import main_bot
from src.export.browser import outline_to_render_slides


def make_legacy_payload(slide_count=10):
    slides = []
    for index in range(slide_count):
        if index == 0:
            title = "Sun'iy intellekt asoslari"
            bullets = ["Taqdimot mavzusi"]
        elif index == slide_count - 1:
            title = "E'tiboringiz uchun rahmat"
            bullets = []
        elif index == slide_count - 2:
            title = "Foydalanilgan manbalar"
            bullets = ["Rasmiy hujjatlar", "Ilmiy maqolalar", "Ochiq ma'lumotlar"]
        elif index == slide_count - 3:
            title = "Xulosa va natijalar"
            bullets = ["Birinchi xulosa", "Ikkinchi xulosa", "Uchinchi xulosa"]
        elif index == 1:
            title = "Taqdimot rejasi"
            bullets = ["Asosiy tushunchalar", "Ishlash tamoyillari", "Amaliy qo'llanish"]
        elif index == 2:
            title = "Mavzuga kirish"
            bullets = ["Birinchi tushuncha", "Ikkinchi tushuncha", "Uchinchi tushuncha"]
        else:
            title = f"Asosiy bo'lim {index}"
            bullets = ["Birinchi dalil", "Ikkinchi dalil", "Uchinchi dalil"]
        slides.append({
            "title": title,
            "subtitle": "Mavzu haqida qisqacha" if index == 0 else "",
            "visual_type": "content",
            "bullets": bullets,
            "speaker_note": "Slayd bo'yicha izoh",
        })
    return {"slides": slides}


class GeminiContractIntegrationTests(unittest.TestCase):
    def parse(self, payload, count=10):
        return main_bot._parse_outline(
            json.dumps(payload, ensure_ascii=False),
            "Sun'iy intellekt asoslari",
            count,
        )

    def test_valid_10_slide_outline_passes_shared_contract(self):
        outline = self.parse(make_legacy_payload())
        self.assertEqual(outline.slide_count, 10)
        self.assertEqual(len(outline.slides), 10)

    def test_valid_25_slide_outline_passes_shared_contract(self):
        outline = self.parse(make_legacy_payload(25), 25)
        self.assertEqual(len(outline.slides), 25)

    def test_chart_payload_is_validated_and_preserved(self):
        payload = make_legacy_payload()
        payload["slides"][3].update({
            "visual_type": "chart",
            "bullets": ["Ko'rsatkichlar taqqoslanishi"],
            "values": [
                {"label": "2024", "value": 12},
                {"label": "2025", "value": 18},
            ],
        })
        outline = self.parse(payload)
        self.assertEqual(outline.slides[3].values[1]["value"], 18)

    def test_invalid_chart_data_is_rejected_instead_of_silently_dropped(self):
        payload = make_legacy_payload()
        payload["slides"][3].update({
            "visual_type": "chart",
            "bullets": ["Ko'rsatkichlar taqqoslanishi"],
            "values": [{"label": "2024", "value": "o'n ikki"}],
        })
        with self.assertRaisesRegex(ValueError, "kontrakti"):
            self.parse(payload)

    def test_table_requires_header_and_at_least_two_data_rows(self):
        payload = make_legacy_payload()
        payload["slides"][3].update({
            "visual_type": "table",
            "bullets": ["Jadvaldagi ma'lumotlar"],
            "rows": [["Yil", "Qiymat"], ["2024", "12"]],
        })
        with self.assertRaisesRegex(ValueError, "kamida 2 ta ma'lumot"):
            self.parse(payload)

    def test_unknown_visual_type_is_rejected(self):
        payload = make_legacy_payload()
        payload["slides"][3]["visual_type"] = "made_up_visual"
        with self.assertRaisesRegex(ValueError, "visual_type"):
            self.parse(payload)

    def test_export_preserves_contract_fixed_slide_roles(self):
        slides = [
            SimpleNamespace(title=f"Slayd {i}", bullets=["A", "B", "C"])
            for i in range(10)
        ]
        slides[0].subtitle = "Mavzu"
        slides[-1].bullets = []
        outline = SimpleNamespace(topic="Test", slide_count=10, slides=slides)
        rendered = outline_to_render_slides(outline)
        self.assertEqual(rendered[0]["role"], "title")
        self.assertEqual(rendered[1]["role"], "agenda")
        self.assertEqual(rendered[2]["role"], "introduction")
        self.assertEqual(rendered[-3]["role"], "conclusion")
        self.assertEqual(rendered[-2]["role"], "references")
        self.assertEqual(rendered[-1]["role"], "thanks")



    def test_valid_first_outline_survives_contract_error_during_quality_repair(self):
        class RepairFailsProvider:
            def __init__(self, **kwargs):
                self.calls = 0

            async def generate_json(self, prompt, max_output_tokens):
                self.calls += 1
                if self.calls == 1:
                    return json.dumps(make_legacy_payload(), ensure_ascii=False)
                raise ContractError("repair javobi kontraktga mos emas")

        provider = RepairFailsProvider()
        with patch.object(main_bot, "GeminiProvider", return_value=provider):
            import asyncio
            outline = asyncio.run(main_bot.generate_outline("Sinov mavzusi", 10))

        self.assertEqual(provider.calls, 2)
        self.assertEqual(outline.slide_count, 10)
        self.assertEqual(len(outline.slides), 10)

    def test_invalid_json_uses_one_bounded_repair_then_terminal_contract_error(self):
        class BrokenProvider:
            def __init__(self, **kwargs):
                self.calls = 0
                self.prompts = []

            async def generate_json(self, prompt, max_output_tokens):
                self.calls += 1
                self.prompts.append(prompt)
                return "{ definitely not valid JSON"

        provider = BrokenProvider()
        with patch.object(main_bot, "GeminiProvider", return_value=provider):
            with self.assertRaises(ContractError):
                import asyncio
                asyncio.run(main_bot.generate_outline("Sinov mavzusi", 10))
        self.assertEqual(provider.calls, 2)
        self.assertIn("validatsiyadan o'tmadi", provider.prompts[1])
        self.assertNotIn("definitely not valid JSON", provider.prompts[1])

if __name__ == "__main__":
    unittest.main()
