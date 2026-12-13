"""Tests for bounded Gemini outline chunk generation."""
from __future__ import annotations

import asyncio
import json
import unittest
from unittest.mock import AsyncMock

import main_bot


class LargeOutlineChunkingTests(unittest.TestCase):
    def test_25_slide_outline_is_requested_as_9_8_8_chunks(self):
        calls = []

        async def generate_json(prompt, max_output_tokens):
            import re
            match = re.search(r"global tartibdagi (\\d+)–(\\d+)-slaydlarni", prompt)
            self.assertIsNotNone(match)
            start, end = map(int, match.groups())
            count = end - start + 1
            calls.append((start, end, count))
            return json.dumps({"slides": [
                {"title": f"Slayd {index}", "bullets": ["Dalil va amaliy misol"],
                 "speaker_note": "Izoh", "visual_type": "content"}
                for index in range(start, end + 1)
            ]}, ensure_ascii=False)

        provider = type("Provider", (), {"generate_json": staticmethod(generate_json)})()
        result = asyncio.run(main_bot._generate_outline_chunks(provider, "Sinov mavzusi", 25, "Asosiy prompt"))
        slides = json.loads(result)["slides"]
        self.assertEqual([len(slides), len(calls)], [25, 3])
        self.assertEqual([item[2] for item in calls], [9, 8, 8])
        self.assertEqual(calls[0][0], 1)
        self.assertEqual(calls[-1][1], 25)

    def test_20_slide_outline_uses_two_ten_slide_chunks(self):
        calls = []

        async def generate_json(prompt, max_output_tokens):
            import re
            match = re.search(r"global tartibdagi (\\d+)–(\\d+)-slaydlarni", prompt)
            start, end = map(int, match.groups())
            calls.append(end - start + 1)
            return json.dumps({"slides": [
                {"title": f"Slayd {index}", "bullets": ["Sinov mazmuni"],
                 "speaker_note": "Izoh", "visual_type": "content"}
                for index in range(start, end + 1)
            ]}, ensure_ascii=False)

        provider = type("Provider", (), {"generate_json": staticmethod(generate_json)})()
        asyncio.run(main_bot._generate_outline_chunks(provider, "Sinov mavzusi", 20, "Asosiy prompt"))
        self.assertEqual(calls, [10, 10])


if __name__ == "__main__":
    unittest.main()
