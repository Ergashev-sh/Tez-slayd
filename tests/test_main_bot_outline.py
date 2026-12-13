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
        with self.assertRaisesRegex(ValueError, "kamida 10 ta slayd"):
            _parse_outline(
                json.dumps(make_outline(9), ensure_ascii=False),
                "Mavzu",
                10,
            )

    def test_normalizes_unknown_visual_types_and_truncates_extra_slides(self):
        for visual, expected in (("timeline", "process"), ("roadmap", "process"), ("steps", "process"), ("versus", "comparison"), ("pros_cons", "comparison"), ("chart", "chart"), ("stats", "chart"), ("numbers", "chart"), ("kpi", "chart"), ("metrics", "chart"), ("grid", "content"), ("cards", "content"), ("summary", "content"), ("conclusion", "content"), ("bullets", "content"), ("unknown_widget", "content"), ("", "content")):
            data = make_outline(10)
            data["slides"][3]["visual_type"] = visual
            if expected == "process":
                data["slides"][3]["steps"] = [
                    {"title": "Birinchi bosqich", "body": "Tayyorgarlik"},
                    {"title": "Ikkinchi bosqich", "body": "Amalga oshirish"},
                ]
            elif expected == "comparison":
                data["slides"][3]["comparison_sides"] = [
                    {"title": "Birinchi yondashuv", "body": "Birinchi yondashuv tavsifi"},
                    {"title": "Ikkinchi yondashuv", "body": "Ikkinchi yondashuv tavsifi"},
                ]
            elif expected == "chart":
                data["slides"][3]["values"] = [
                    {"label": "Birinchi ko‘rsatkich", "value": 10},
                    {"label": "Ikkinchi ko‘rsatkich", "value": 20},
                ]
            result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
            self.assertEqual(result.slides[3].visual_type, expected)

        data = make_outline(10)
        data["slides"].append({
            "title": "Ortiqcha slayd", "bullets": ["Qo‘shimcha"],
            "speaker_note": "Kesilishi kerak",
        })
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        self.assertEqual(result.slide_count, 10)
        self.assertEqual(len(result.slides), 10)

    def test_normalizes_empty_titles_and_invalid_bullet_items(self):
        data = make_outline(10)
        data["slides"][3]["title"] = " "
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        self.assertTrue(result.slides[3].title.startswith("Mavzu"))
        self.assertTrue(result.slides[3].title)

        data = make_outline(10)
        data["slides"][3]["bullets"] = [
            "To‘g‘ri birinchi matn", 42, "To‘g‘ri ikkinchi matn",
            "To‘g‘ri uchinchi matn",
        ]
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        self.assertEqual(len(result.slides[3].bullets), 3)

    def test_normalizes_short_body_content_and_nonempty_thanks_slide(self):
        data = make_outline(10)
        data["slides"][4]["bullets"] = ["Faqat bitta fikr"]
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        self.assertEqual(result.slides[4].bullets, ["Faqat bitta fikr"])

        data = make_outline(10)
        data["slides"][-1]["bullets"] = ["Ortiqcha matn"]
        data["slides"][-1]["visual_type"] = "chart"
        data["slides"][-1]["subtitle"] = "Rahmatdan oldingi ortiqcha izoh"
        data["slides"][-1]["values"] = [
            {"label": "A", "value": 1}, {"label": "B", "value": 2}
        ]
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        thanks = result.slides[-1]
        self.assertEqual(thanks.title, "E’tiboringiz uchun rahmat")
        self.assertEqual(thanks.bullets, [])
        self.assertEqual(thanks.visual_type, "content")
        self.assertEqual(thanks.subtitle, "")
        self.assertEqual(thanks.values, [])

    def test_normalizes_repeated_titles_and_caps_excess_bullets(self):
        data = make_outline(10)
        data["slides"][4]["title"] = data["slides"][3]["title"]
        data["slides"][4]["bullets"] = [
            "Birinchi mazmunli fikr", "Ikkinchi mazmunli fikr",
            "Uchinchi mazmunli fikr", "To‘rtinchi ortiqcha fikr",
            "Beshinchi ortiqcha fikr", "Oltinchi ortiqcha fikr",
        ]
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        self.assertNotEqual(result.slides[4].title, result.slides[3].title)
        self.assertEqual(len(result.slides[4].bullets), 5)

        data = make_outline(10)
        data["slides"][4]["bullets"][0] = "A" * 301
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        self.assertEqual(len(result.slides[4].bullets[0]), 280)

    def test_final_thanks_slide_with_horizon_style_payload_is_normalized(self):
        data = make_outline(25)
        data["slides"][-1].update({
            "title": "",
            "visual_type": "timeline",
            "bullets": ["Horizon uchun ortiqcha matn", "Yana bir ortiqcha izoh"],
            "subtitle": "Bu matn rahmat slaydida qolmasligi kerak",
            "steps": [
                {"title": "Yakuniy bosqich", "body": "Ortiqcha mazmun"},
                {"title": "Keyingi bosqich", "body": "Boshqa matn"},
            ],
        })
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Horizon", 25)
        thanks = result.slides[-1]
        self.assertEqual(thanks.title, "E’tiboringiz uchun rahmat")
        self.assertEqual(thanks.bullets, [])
        self.assertEqual(thanks.visual_type, "content")
        self.assertEqual(thanks.subtitle, "")
        self.assertEqual(thanks.steps, [])

    def test_comparison_placeholder_headings_are_replaced_with_topic_specific_titles(self):
        data = make_outline(10)
        data["slides"][3].update({
            "visual_type": "comparison",
            "comparison_sides": [
                {"title": "1-qism", "body": "Quyosh energiyasi elektr ishlab chiqaradi", "bullets": ["Toza energiya manbai"]},
                {"title": "Part 2", "body": "Shamol turbinalari havo oqimidan foydalanadi", "bullets": ["Qayta tiklanuvchi manba"]},
            ],
        })
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        headings = [side["title"] for side in result.slides[3].comparison_sides]
        self.assertEqual(headings, [
            "Quyosh energiyasi elektr ishlab chiqaradi",
            "Shamol turbinalari havo oqimidan foydalanadi",
        ])

    def test_comparison_without_two_semantic_sides_is_rejected(self):
        data = make_outline(10)
        data["slides"][3]["visual_type"] = "comparison"
        data["slides"][3]["comparison_sides"] = []
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        self.assertEqual(result.slides[3].visual_type, "content")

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
        self.assertEqual(result.slides[3].visual_type, "chart")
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

    def test_normalizes_null_bullets_for_structural_slide_positions(self):
        data = make_outline(10)
        for index in (0, 1, 2, 7, 8, 9):
            data["slides"][index]["bullets"] = None
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        for index in (0, 1, 2, 7, 8, 9):
            self.assertEqual(result.slides[index].bullets, [], f"slide {index + 1}")

    def test_accepts_missing_bullets_on_final_thanks_slide(self):
        data = make_outline(10)
        data["slides"][-1].pop("bullets")
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        self.assertEqual(result.slides[-1].bullets, [])

    def test_non_string_visual_type_is_normalized_to_content(self):
        data = make_outline(10)
        data["slides"][3]["visual_type"] = ["not", "a", "type"]
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        self.assertEqual(result.slides[3].visual_type, "content")

    def test_normalizes_the_final_thanks_title(self):
        data = make_outline(10)
        data["slides"][-1]["title"] = "Yakun"
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Mavzu", 10)
        self.assertEqual(result.slides[-1].title, "E’tiboringiz uchun rahmat")

    def test_self_heals_cover_thanks_and_content_bullet_limits(self):
        data = make_outline(10)
        data["slides"][0]["bullets"] = [
            "  Birinchi izoh  ", "Ikkinchi izoh", "Uchinchi izoh",
            "To‘rtinchi izoh", "Beshinchi izoh",
        ]
        data["slides"][-1]["bullets"] = ["Rahmat 1", "Rahmat 2", "Rahmat 3"]
        data["slides"][3]["bullets"] = [f"Band {i}" for i in range(10)]
        data["slides"][4]["visual_type"] = "not-a-real-visual"
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Biznes reja", 10)
        self.assertEqual(len(result.slides[0].bullets), 3)
        self.assertEqual(result.slides[-1].bullets, [])
        self.assertEqual(len(result.slides[3].bullets), 5)
        self.assertEqual(result.slides[4].visual_type, "content")

    def test_empty_content_bullets_are_built_from_subtitle_notes_or_content(self):
        data = make_outline(10)
        data["slides"][3].update({
            "bullets": [], "subtitle": "Sarlavha ostidagi mazmunli izoh",
            "speaker_note": "Taqdimotchi qaydi",
        })
        data["slides"][4].update({
            "bullets": [], "subtitle": "", "speaker_note": "",
            "content": "Ichki kontent maydonidagi mazmun",
        })
        data["slides"][5].update({
            "bullets": [], "subtitle": "", "speaker_note": "", "content": "",
        })
        result = _parse_outline(json.dumps(data, ensure_ascii=False), "Biznes reja", 10)
        self.assertIn("Sarlavha ostidagi", result.slides[3].bullets[0])
        self.assertIn("Ichki kontent", result.slides[4].bullets[0])
        self.assertTrue(result.slides[5].bullets[0])


if __name__ == "__main__":
    unittest.main()
