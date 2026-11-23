import unittest

from content_quality import validate_slide_content


def make_content(slide_count=10):
    plans = 3 if slide_count == 10 else 5
    data = {
        "KIRISH_MATNI": " ".join(["Kirish mazmuni dolzarblik maqsad vazifalar haqida muhim ma'lumot beradi"] * 4),
        "XULOSA": " ".join(["Xulosa natijalarni umumlashtiradi va asosiy fikrlarni mustahkamlaydi"] * 4),
        "ADABIYOTLAR": "1. Birinchi manba\n2. Ikkinchi manba\n3. Uchinchi manba\n4. To‘rtinchi manba",
    }
    for index in range(1, plans + 1):
        data[f"REJA_{index}"] = f"{index}-reja"
        data[f"REJA_{index}_SARLAVHA"] = f"Reja mavzusi {index}"
        data[f"REJA_{index}_MATN"] = " ".join([f"{index}-reja bo‘yicha batafsil tushuntirish va amaliy misollar keltiriladi"] * 4)
    if slide_count == 10:
        data["REJA_3_MATN_2"] = " ".join(["Uchinchi rejaning davomida qo‘shimcha tahlil va natijalar bayon etiladi"] * 4)
    elif slide_count == 15:
        for index in range(1, 5):
            data[f"REJA_{index}_MATN_2"] = " ".join([f"{index}-rejaning ikkinchi qismida qo‘shimcha dalillar va izohlar beriladi"] * 4)
    else:
        for index in range(1, 6):
            data[f"REJA_{index}_MATN_2"] = " ".join([f"{index}-rejaning ikkinchi qismida qo‘shimcha dalillar va izohlar beriladi"] * 4)
            if index <= 4:
                data[f"REJA_{index}_MATN_3"] = " ".join([f"{index}-rejaning uchinchi qismida amaliy misollar va tahliliy natijalar yoritiladi"] * 4)
    return data


class ContentQualityTests(unittest.TestCase):
    def test_valid_10_slide_content(self):
        report = validate_slide_content(make_content(10), 10)
        self.assertTrue(report["valid"])
        self.assertEqual(report["body_slide_count"], 4)

    def test_valid_15_slide_content(self):
        report = validate_slide_content(make_content(15), 15)
        self.assertEqual(report["body_slide_count"], 9)

    def test_valid_20_slide_content(self):
        report = validate_slide_content(make_content(20), 20)
        self.assertEqual(report["body_slide_count"], 14)

    def test_rejects_missing_third_part_in_20_slide_format(self):
        data = make_content(20)
        data["REJA_2_MATN_3"] = ""
        with self.assertRaisesRegex(ValueError, "juda qisqa"):
            validate_slide_content(data, 20)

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
