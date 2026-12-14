"""Regression tests for chunked generation of large presentation outlines."""
from __future__ import annotations

import asyncio
import json
import re
import unittest

import main_bot


class LargeOutlineChunkingTests(unittest.TestCase):
    def _provider(self, slide_count, calls):
        async def generate_json(prompt, max_output_tokens):
            if "STRUKTURAVIY OUTLINE yarat" in prompt:
                return json.dumps({"slides": [
                    {"title": f"Reja sarlavhasi {i}", "visual_type": "content",
                     "key_points": [f"Asosiy yo'nalish {i}"]}
                    for i in range(1, slide_count + 1)
                ]}, ensure_ascii=False)
            match = re.search(r"global tartibdagi (\d+)–(\d+)", prompt)
            self.assertIsNotNone(match)
            start, end = map(int, match.groups())
            calls.append(end - start + 1)
            return json.dumps({"slides": [
                {"title": f"Draft {i}", "visual_type": "content",
                 "bullets": ["Dalil va amaliy misol"], "speaker_note": "Izoh"}
                for i in range(start, end + 1)
            ]}, ensure_ascii=False)
        return type("Provider", (), {"generate_json": staticmethod(generate_json)})()

    def test_25_slide_outline_is_requested_as_9_8_8_chunks(self):
        calls = []
        result = asyncio.run(main_bot._generate_outline_chunks(
            self._provider(25, calls), "Sinov mavzusi", 25, "Asosiy prompt"
        ))
        slides = json.loads(result)["slides"]
        self.assertEqual(len(slides), 25)
        self.assertEqual(calls, [9, 8, 8])
        self.assertEqual(slides[0]["title"], "Reja sarlavhasi 1")
        self.assertEqual(slides[-1]["title"], "E’tiboringiz uchun rahmat")

    def test_30_slide_outline_uses_three_ten_slide_chunks_and_global_layouts(self):
        calls = []
        result = asyncio.run(main_bot._generate_outline_chunks(
            self._provider(30, calls), "Sinov mavzusi", 30, "Asosiy prompt"
        ))
        slides = json.loads(result)["slides"]
        self.assertEqual(len(slides), 30)
        self.assertEqual(calls, [10, 10, 10])
        layouts = [slide["layout_type"] for slide in slides]
        self.assertEqual(layouts[0], "hero_title")
        self.assertEqual(layouts[-1], "hero_title")
        for index in range(2, len(layouts) - 3):
            self.assertFalse(layouts[index] == layouts[index - 1] == layouts[index - 2])

    def test_20_slide_outline_uses_two_ten_slide_chunks(self):
        calls = []
        result = asyncio.run(main_bot._generate_outline_chunks(
            self._provider(20, calls), "Sinov mavzusi", 20, "Asosiy prompt"
        ))
        self.assertEqual(len(json.loads(result)["slides"]), 20)
        self.assertEqual(calls, [10, 10])


if __name__ == "__main__":
    unittest.main()
