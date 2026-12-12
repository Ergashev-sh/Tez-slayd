import unittest

from content_quality import validate_slide_content
from quality_engine import assess_slide_content
from slide_structure import content_field, get_slide_structure


def make_content(slide_count=10):
    structure = get_slide_structure(slide_count)
    data = {
        "KIRISH_MATNI": " ".join(["Kirish mazmuni dolzarblik maqsad vazifalar haqida muhim ma'lumot beradi"] * 4),
        "XULOSA": " ".join(["Xulosa natijalarni umumlashtiradi va asosiy fikrlarni mustahkamlaydi"] * 4),
        "ADABIYOTLAR": "1. Birinchi manba\n2. Ikkinchi manba\n3. Uchinchi manba\n4. To‘rtinchi manba",
    }
    for index in range(1, structure["plans_count"] + 1):
        data[f"REJA_{index}"] = f"{index}-reja"
        data[f"REJA_{index}_SARLAVHA"] = f"Reja mavzusi {index}"
        for part in range(1, structure["plan_parts"][index - 1] + 1):
            data[content_field(index, part)] = " ".join([
                f"{index}-reja {part}-qismida batafsil tushuntirish va amaliy misollar keltiriladi"
            ] * 4)
    return data


class ContentQualityTests(unittest.TestCase):
    def test_every_slide_count_from_10_to_25_is_valid(self):
        for count in range(10, 26):
            with self.subTest(slide_count=count):
                report = validate_slide_content(make_content(count), count)
                self.assertTrue(report["valid"])
                self.assertEqual(report["body_slide_count"], count - 6)
                self.assertEqual(sum(report["plan_parts"]), count - 6)

    def test_cover_and_thanks_short_text_do_not_trigger_quality_repair(self):
        slides = [
            {"title": "Sun’iy intellekt", "layout": "title", "bullets": ["Talabalar uchun taqdimot"]},
            *[
                {"title": f"{i}-slayd", "layout": "single_focus",
                 "bullets": ["Mazmunli tushuntirish va amaliy misollar " * 5]}
                for i in range(2, 10)
            ],
            {"title": "E’tiboringiz uchun rahmat", "layout": "thanks", "bullets": []},
        ]
        report = assess_slide_content(slides)
        self.assertFalse(report["slides"][0]["shallow"])
        self.assertFalse(report["slides"][-1]["shallow"])
        self.assertFalse(any("1-slayd juda qisqa" in issue for issue in report["issues"]))
        self.assertFalse(any("10-slayd juda qisqa" in issue for issue in report["issues"]))

    def test_structural_visual_slides_are_exempt_from_minimum_word_count(self):
        slides = [
            {"title": "Muqova", "layout": "title"},
            {"title": "Jadval", "layout": "data_table"},
            {"title": "Diagramma", "layout": "chart"},
            {"title": "Rasm", "layout": "visual_story"},
            {"title": "Taqqoslash", "layout": "comparison"},
            {"title": "Jarayon", "layout": "process"},
            {"title": "Vaqt jadvali", "layout": "timeline"},
            {"title": "Ikki ustun", "layout": "two_column"},
            {"title": "Iqtibos", "layout": "quote"},
            {"title": "Asosiy mazmun", "layout": "single_focus", "bullets": [" ".join(["mazmun"] * 50)]},
            {"title": "Manbalar", "layout": "references", "bullets": [" ".join(["manba"] * 50)]},
            {"title": "Oxirgi slayd", "layout": "single_focus"},
        ]
        report = assess_slide_content(slides)
        for slide in report["slides"][:9]:
            self.assertFalse(slide["shallow"], slide)
        self.assertFalse(report["slides"][-1]["shallow"])

    def test_short_structural_roles_and_positions_skip_minimum_word_gate(self):
        slides = [
            {"title": "Muqova", "layout": "title", "bullets": None},
            {"title": "Reja", "layout": "agenda", "bullets": None},
            {"title": "Kirish", "layout": "introduction", "bullets": None},
            *[
                {"title": f"{index}-slayd", "layout": "single_focus", "bullets": [" ".join(["mazmun"] * 50)]}
                for index in range(4, 8)
            ],
            {"title": "Xulosa", "layout": "conclusion", "bullets": None},
            {"title": "Manbalar", "layout": "references", "bullets": None},
            {"title": "Rahmat", "layout": "thanks", "bullets": None},
        ]
        report = assess_slide_content(slides)
        for index in (0, 1, 2, 7, 8, 9):
            self.assertFalse(report["slides"][index]["shallow"], report["slides"][index])
        self.assertFalse(any("juda qisqa" in issue for issue in report["issues"]))

    def test_10_slide_content_keeps_legacy_plan_distribution(self):
        report = validate_slide_content(make_content(10), 10)
        self.assertEqual(report["plan_parts"], [1, 1, 2])

    def test_25_slide_content_uses_four_content_parts_for_first_four_plans(self):
        report = validate_slide_content(make_content(25), 25)
        self.assertEqual(report["plan_parts"], [4, 4, 4, 4, 3])

    def test_rejects_missing_fourth_part_in_25_slide_format(self):
        data = make_content(25)
        data["REJA_2_MATN_4"] = ""
        with self.assertRaisesRegex(ValueError, "yetishmayapti"):
            validate_slide_content(data, 25)

    def test_rejects_near_empty_slide_text(self):
        data = make_content()
        data["REJA_1_MATN"] = "Juda qisqa matn."
        with self.assertRaisesRegex(ValueError, "juda qisqa"):
            validate_slide_content(data, 10)

    def test_warns_on_short_but_usable_slide_text(self):
        data = make_content()
        data["REJA_1_MATN"] = "Bu slayd qisqa, ammo mazmunli fikrni aniq va tushunarli yetkazadi."
        report = validate_slide_content(data, 10)
        self.assertTrue(report["valid"])
        self.assertTrue(report["warnings"])

    def test_rejects_duplicate_plan_titles(self):
        data = make_content()
        data["REJA_2_SARLAVHA"] = data["REJA_1_SARLAVHA"]
        with self.assertRaisesRegex(ValueError, "sarlavhalari takrorlangan"):
            validate_slide_content(data, 10)

    def test_warns_on_duplicate_body_instead_of_failing_order(self):
        data = make_content()
        data["REJA_2_MATN"] = data["REJA_1_MATN"]
        report = validate_slide_content(data, 10)
        self.assertTrue(report["valid"])
        self.assertTrue(any("takrorlangan" in warning for warning in report["warnings"]))

    def test_rejects_non_object_payload(self):
        with self.assertRaisesRegex(ValueError, "JSON obyekt"):
            validate_slide_content(None, 10)

    def test_rejects_non_string_required_field(self):
        data = make_content()
        data["KIRISH_MATNI"] = 123
        with self.assertRaisesRegex(ValueError, "matn turi noto‘g‘ri"):
            validate_slide_content(data, 10)

    def test_rejects_empty_normalized_reference(self):
        data = make_content()
        data["ADABIYOTLAR"] = "1. !!!\n2. Ikkinchi manba\n3. Uchinchi manba"
        with self.assertRaisesRegex(ValueError, "nomi bo‘sh"):
            validate_slide_content(data, 10)

    def test_warns_on_numbered_duplicate_references(self):
        data = make_content()
        data["ADABIYOTLAR"] = (
            "1. O‘zbekiston Respublikasi qonunchiligi\n"
            "2) O‘zbekiston Respublikasi qonunchiligi\n"
            "III. Informatika asoslari"
        )
        report = validate_slide_content(data, 10)
        self.assertTrue(report["valid"])
        self.assertTrue(any("takroriy manba" in warning for warning in report["warnings"]))

    def test_rejects_missing_references(self):
        data = make_content()
        data["ADABIYOTLAR"] = "Bitta manba"
        with self.assertRaisesRegex(ValueError, "kamida 3 ta"):
            validate_slide_content(data, 10)

    def test_rejects_inactive_second_part_in_10_slide_format(self):
        data = make_content(10)
        data["REJA_1_MATN_2"] = "Bu formatda ishlatilmasligi kerak bo‘lgan ortiqcha matn."
        with self.assertRaisesRegex(ValueError, "bo‘sh qolishi kerak"):
            validate_slide_content(data, 10)

    def test_rejects_inactive_second_part_in_15_slide_format(self):
        data = make_content(15)
        data["REJA_5_MATN_2"] = "Bu formatda ishlatilmasligi kerak bo‘lgan ortiqcha matn."
        with self.assertRaisesRegex(ValueError, "bo‘sh qolishi kerak"):
            validate_slide_content(data, 15)


if __name__ == "__main__":
    unittest.main()
