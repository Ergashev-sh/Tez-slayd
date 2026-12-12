"""Regression tests for the production Gemini outline contract.

The final-slide check deliberately treats Uzbek apostrophes as orthographic marks.
"""

import json
import unittest

from main_bot import _parse_outline


def make_outline(count: int) -> dict:
    slides = []
    for number in range(1, count + 1):
        if number == 1:
            slides.append({
                "title": "Sun’iy intellekt asoslari",
                "bullets": ["Ilmiy taqdimot"],
                "speaker_note": "Kirish",
            })
        elif number == count:
            slides.append({
                "title": "E’tiboringiz uchun rahmat!",
                "bullets": [],
                "speaker_note": "",
            })
        else:
            slides.append({
                "title": f"{number}-slayd mavzusi",
                "bullets": ["Birinchi mazmunli fikr", "Ikkinchi mazmunli fikr", "Uchinchi mazmunli fikr"],
                "speaker_note": "Taqdimotchi uchun izoh",
            })
    return {"slides": slides}


class MainBotOutlineTests(unittest.TestCase):
    def test_accepts_every_supported_slide_count(self):
        for count in range(10, 26):
            with self.subTest(slide_count=count):
                result = _parse_outline(
                    json.dumps(make_outline(count), ensure_ascii=False),
                    "Sun’iy intellekt",
                    count,
                )
                self.assertEqual(result.slide_count, count)
                self.assertEqual(len(result.slides), count)
                self.assertEqual(result.slides[-1].bullets, [])

    def test_rejects_slide_count_outside_supported_range(self):
        for count in (9, 26):
            with self.subTest(slide_count=count):
                with self.assertRaisesRegex(ValueError, "10 dan 25"):
                    _parse_outline("{}", "Mavzu", count)

    def test_rejects_wrong_number_of_generated_slides(self):
        with self.assertRaisesRegex(ValueError, "aynan 10 ta slayd"):
            _parse_outline(
                json.dumps(make_outline(9), ensure_ascii=False),
                "Mavzu",
                10,
            )

    def test_rejects_empty_title_and_invalid_bullet_types(self):
        data = make_outline(10)
        data["slides"][3]["title"] = " "
        with self.assertRaisesRegex(ValueError, "sarlavhasi"):
            _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)

        data = make_outline(10)
        data["slides"][3]["bullets"] = ["To‘g‘ri matn", 42, "Yana matn"]
        with self.assertRaisesRegex(ValueError, "noto‘g‘ri bullet"):
            _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)

    def test_rejects_short_body_content_and_nonempty_thanks_slide(self):
        data = make_outline(10)
        data["slides"][4]["bullets"] = ["Faqat bitta fikr"]
        with self.assertRaisesRegex(ValueError, "3 tadan 5 tagacha"):
            _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)

        data = make_outline(10)
        data["slides"][-1]["bullets"] = ["Ortiqcha matn"]
        with self.assertRaisesRegex(ValueError, "bullet matnlari"):
            _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)

    def test_rejects_repeated_titles_and_overflowing_bullets(self):
        data = make_outline(10)
        data["slides"][4]["title"] = data["slides"][3]["title"]
        with self.assertRaisesRegex(ValueError, "takrorlangan sarlavha"):
            _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)

        data = make_outline(10)
        data["slides"][4]["bullets"][0] = "A" * 301
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        self.assertEqual(len(result.slides[4].bullets[0]), 280)

    def test_accepts_grounded_structured_visual_data(self):
        data = make_outline(10)
        data["slides"][3].update({
            "visual_type": "chart",
            "values": [
                {"label": "2024", "value": 12, "unit": "%"},
                {"label": "2025", "value": 18, "unit": "%"},
            ],
        })
        data["slides"][4].update({
            "visual_type": "table",
            "rows": [["Ko‘rsatkich", "Qiymat"], ["A", "10"], ["B", "12"]],
        })
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        self.assertEqual(result.slides[3].visual_type, "content")
        self.assertEqual(result.slides[4].visual_type, "content")
        self.assertEqual(result.slides[3].values[1]["value"], 18)
        self.assertEqual(result.slides[4].rows[1][1], "10")

    def test_normalizes_structured_visual_bullets(self):
        data = make_outline(10)
        data["slides"][3].update({
            "visual_type": "chart",
            "bullets": [
                "Birinchi fikr", "Ikkinchi fikr", "Uchinchi fikr", "To'rtinchi ortiqcha fikr"
            ],
            "values": [
                {"label": "2024", "value": 12},
                {"label": "2025", "value": 18},
            ],
        })
        data["slides"][4].update({
            "visual_type": "table",
            "bullets": [],
            "rows": [
                ["Ko'rsatkich", "Qiymat"],
                ["A", "10"],
                ["B", "12"],
            ],
        })

        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        self.assertEqual(result.slides[3].bullets, [
            "Birinchi fikr", "Ikkinchi fikr", "Uchinchi fikr"
        ])
        self.assertEqual(len(result.slides[4].bullets), 1)
        self.assertIn("Ko'rsatkich", result.slides[4].bullets[0])
        self.assertEqual(result.slides[4].visual_type, "table")

    def test_missing_bullets_are_normalized_for_cover_and_structural_slides(self):
        data = make_outline(10)
        data["slides"][0].pop("bullets")
        data["slides"][3].update({
            "visual_type": "chart",
            "bullets": None,
            "values": [{"label": "2024", "value": 12}, {"label": "2025", "value": 18}],
        })
        data["slides"][4].update({
            "visual_type": "table",
            "bullets": None,
            "rows": [["Ko‘rsatkich", "Qiymat"], ["A", "10"], ["B", "12"]],
        })
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        self.assertEqual(result.slides[0].bullets, [])
        self.assertTrue(result.slides[3].bullets)
        self.assertTrue(result.slides[4].bullets)

    def test_truncates_overlong_bullets_at_280_character_word_boundary(self):
        data = make_outline(10)
        original = ("Mazmunli so‘z " * 30).strip()
        data["slides"][3]["bullets"][0] = original
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        bullet = result.slides[3].bullets[0]
        self.assertLessEqual(len(bullet), 280)
        self.assertTrue(original.startswith(bullet))
        self.assertFalse(bullet.endswith(" "))
        self.assertFalse(bullet.endswith("Mazmunli so"))

    def test_accepts_missing_bullets_on_final_thanks_slide(self):
        data = make_outline(10)
        data["slides"][-1].pop("bullets")
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        self.assertEqual(result.slides[-1].bullets, [])

    def test_normalizes_gemini_aliases_body_and_realistic_outline(self):
        data = make_outline(10)
        data["slides"][0]["bullets"] = None
        data["slides"][-1]["title"] = "Katta rahmat sizga"
        data["slides"][-1]["bullets"] = None
        data["slides"][3].update({
            "visual_type": "kpi_stats",
            "bullets": ["Ko‘rsatkichlar tahlili va amaliy natijalar Ko‘rsatkichlar tahlili va amaliy natijalar Ko‘rsatkichlar tahlili va amaliy natijalar Ko‘rsatkichlar tahlili va amaliy natijalar Ko‘rsatkichlar tahlili va amaliy natijalar aniq natijalar asoslandi."],
        })
        data["slides"][4]["visual_type"] = "two_column"
        data["slides"][-3]["bullets"] = None
        data["slides"][-3]["body"] = "Natija birinchi yo‘nalishda yaxshilandi."
        data["slides"][-2]["bullets"] = None
        data["slides"][-2]["body"] = "Rasmiy hisobotlar va ilmiy manbalar."

        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        self.assertEqual(result.slides[0].bullets, [])
        self.assertEqual(result.slides[-1].bullets, [])
        self.assertEqual(result.slides[-1].title, "Katta rahmat sizga")
        self.assertEqual(result.slides[3].visual_type, "content")
        self.assertEqual(result.slides[4].visual_type, "content")
        self.assertEqual(len(result.slides[3].bullets[0]), 240)
        self.assertTrue(result.slides[-3].bullets)
        self.assertTrue(result.slides[-2].bullets)

    def test_invalid_visual_type_is_rejected(self):
        data = make_outline(10)
        data["slides"][3]["visual_type"] = ["not", "a", "type"]
        with self.assertRaisesRegex(ValueError, "visual_type"):
            _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)

    def test_requires_the_final_thanks_title(self):
        data = make_outline(10)
        data["slides"][-1]["title"] = "Yakun"
        with self.assertRaisesRegex(ValueError, "E’tiboringiz uchun rahmat"):
            _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)


if __name__ == "__main__":
    unittest.main()
