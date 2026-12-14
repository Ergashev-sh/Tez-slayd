"""End-to-end unit tests for large-deck structural planning and chunk generation."""
from __future__ import annotations

import asyncio
import json
import re
import unittest

import main_bot


class LargeDeckGenerationTests(unittest.TestCase):
    def test_25_slide_deck_uses_structure_then_three_content_chunks(self):
        calls = []

        async def generate_json(prompt, max_output_tokens):
            calls.append((prompt, max_output_tokens))
            if "STRUKTURAVIY OUTLINE yarat" in prompt:
                return json.dumps({"slides": [
                    {
                        "title": f"Reja sarlavhasi {index}",
                        "visual_type": "content",
                        "key_points": [f"Asosiy yo'nalish {index}", "Dalil va misol"],
                    }
                    for index in range(1, 26)
                ]}, ensure_ascii=False)

            match = re.search(r"global tartibdagi (\d+)–(\d+)", prompt)
            self.assertIsNotNone(match, "Chunk prompt should identify its global slide range")
            start, end = map(int, match.groups())
            self.assertIn("GLOBAL STRUCTURAL OUTLINE", prompt)
            return json.dumps({"slides": [
                {
                    "title": f"Generated title {index}",
                    "visual_type": "comparison",
                    "subtitle": "Mazmunli izoh",
                    "bullets": ["Dalil va amaliy misol"],
                    "speaker_note": "Taqdimotchi izohi",
                }
                for index in range(start, end + 1)
            ]}, ensure_ascii=False)

        provider = type("Provider", (), {"generate_json": staticmethod(generate_json)})()
        raw = asyncio.run(main_bot._generate_outline_chunks(
            provider, "Sun'iy intellekt", 25, "To'liq outline prompt"
        ))
        slides = json.loads(raw)["slides"]

        self.assertEqual(len(calls), 4)  # one compact structure + three content chunks
        self.assertIn("STRUKTURAVIY OUTLINE yarat", calls[0][0])
        self.assertEqual([len(slides), len(calls)], [25, 4])
        chunk_sizes = []
        for prompt, _ in calls[1:]:
            match = re.search(r"global tartibdagi (\d+)–(\d+)", prompt)
            self.assertIsNotNone(match)
            start, end = map(int, match.groups())
            chunk_sizes.append(end - start + 1)
        self.assertEqual(chunk_sizes, [9, 8, 8])
        self.assertEqual(
            [slides[i]["title"] for i in (0, 8, 9, 16, 17, 24)],
            [
                "Reja sarlavhasi 1", "Reja sarlavhasi 9",
                "Reja sarlavhasi 10", "Reja sarlavhasi 17",
                "Reja sarlavhasi 18", "E’tiboringiz uchun rahmat",
            ],
        )
        layouts = [slide["layout_type"] for slide in slides]
        self.assertIn("comparison_columns", layouts)
        for index in range(2, len(layouts)):
            self.assertFalse(layouts[index] == layouts[index - 1] == layouts[index - 2])

    def test_21_slide_deck_keeps_batches_bounded_with_small_final_batch(self):
        calls = []

        async def generate_json(prompt, max_output_tokens):
            if "STRUKTURAVIY OUTLINE yarat" in prompt:
                return json.dumps({"slides": [
                    {"title": f"Slide {i}", "visual_type": "content", "key_points": ["Point"]}
                    for i in range(1, 22)
                ]})
            match = re.search(r"global tartibdagi ([0-9]+)–([0-9]+)", prompt)
            start, end = map(int, match.groups())
            calls.append(end - start + 1)
            return json.dumps({"slides": [
                {"title": f"Draft {i}", "visual_type": "content", "bullets": ["Point"]}
                for i in range(start, end + 1)
            ]})

        provider = type("Provider", (), {"generate_json": staticmethod(generate_json)})()
        result = asyncio.run(main_bot._generate_outline_chunks(provider, "IoT", 21, "Prompt"))
        self.assertEqual(len(json.loads(result)["slides"]), 21)
        self.assertEqual(calls, [8, 8, 5])

    def test_20_slide_deck_uses_two_ten_slide_content_chunks(self):
        calls = []

        async def generate_json(prompt, max_output_tokens):
            calls.append(prompt)
            if "STRUKTURAVIY OUTLINE yarat" in prompt:
                return json.dumps({"slides": [
                    {"title": f"Slide {i}", "visual_type": "content", "key_points": ["Point"]}
                    for i in range(1, 21)
                ]})
            match = re.search(r"global tartibdagi (\d+)–(\d+)", prompt)
            start, end = map(int, match.groups())
            return json.dumps({"slides": [
                {"title": f"Draft {i}", "visual_type": "content", "bullets": ["Point"]}
                for i in range(start, end + 1)
            ]})

        provider = type("Provider", (), {"generate_json": staticmethod(generate_json)})()
        result = asyncio.run(main_bot._generate_outline_chunks(provider, "IoT", 20, "Prompt"))
        self.assertEqual(len(json.loads(result)["slides"]), 20)
        self.assertEqual(len(calls), 3)  # structure + 10 + 10
        self.assertEqual(
            [int(re.search(r"global tartibdagi (\d+)–(\d+)", p).group(2))
             - int(re.search(r"global tartibdagi (\d+)–(\d+)", p).group(1)) + 1
             for p in calls[1:]],
            [10, 10],
        )


if __name__ == "__main__":
    unittest.main()
