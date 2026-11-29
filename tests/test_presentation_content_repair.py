import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from content_quality import validate_slide_content
from presentation import generate_slide_content


def valid_content():
    data = {
        "KIRISH_MATNI": " ".join(["Kirish mavzuning dolzarbligi maqsadi va vazifalarini batafsil yoritadi"] * 4),
        "XULOSA": " ".join(["Xulosa asosiy natijalarni umumlashtirib muhim ilmiy fikrlarni mustahkamlaydi"] * 4),
        "ADABIYOTLAR": "1. O‘zbekiston Respublikasi qonunchilik ma’lumotlari\n2. Informatika asoslari\n3. Axborot texnologiyalari",
    }
    for i in range(1, 4):
        data[f"REJA_{i}"] = f"{i}-reja"
        data[f"REJA_{i}_SARLAVHA"] = f"Mustaqil mavzu {i}"
        data[f"REJA_{i}_MATN"] = " ".join([f"{i}-reja bo‘yicha nazariy tushuncha va amaliy tahlil muhim natijalarni ko‘rsatadi"] * 4)
    data["REJA_3_MATN_2"] = " ".join(["Uchinchi rejaning davomi qo‘shimcha misollar va tahliliy xulosalarni batafsil yoritadi"] * 4)
    for i in (1, 2):
        data[f"REJA_{i}_MATN_2"] = ""
    return data


def valid_content_15():
    data = valid_content()
    for index in range(1, 6):
        data[f"REJA_{index}"] = f"{index}-reja"
        data[f"REJA_{index}_SARLAVHA"] = f"Mustaqil mavzu {index}"
        data[f"REJA_{index}_MATN"] = " ".join([
            f"{index}-reja bo‘yicha nazariy tahlil va amaliy misollar muhim natijalarni batafsil yoritadi"
        ] * 4)
        data[f"REJA_{index}_MATN_2"] = (
            " ".join([
                f"{index}-rejaning ikkinchi qismida qo‘shimcha dalillar va tahliliy natijalar keng yoritiladi"
            ] * 4)
            if index <= 4 else ""
        )
    return data


def valid_content_25():
    data = {
        "KIRISH_MATNI": " ".join(["Kirish mavzuning dolzarbligi maqsadi va vazifalarini batafsil yoritadi"] * 4),
        "XULOSA": " ".join(["Xulosa asosiy natijalarni umumlashtirib muhim ilmiy fikrlarni mustahkamlaydi"] * 4),
        "ADABIYOTLAR": "1. O‘zbekiston Respublikasi qonunchilik ma’lumotlari\n2. Informatika asoslari\n3. Axborot texnologiyalari",
    }
    for plan, part_count in enumerate((4, 4, 4, 4, 3), 1):
        data[f"REJA_{plan}"] = f"{plan}-reja"
        data[f"REJA_{plan}_SARLAVHA"] = f"Mustaqil mavzu {plan}"
        for part in range(1, part_count + 1):
            suffix = "" if part == 1 else f"_{part}"
            data[f"REJA_{plan}_MATN{suffix}"] = " ".join([
                f"{plan}-reja {part}-qismida nazariy tushuncha va amaliy tahlil muhim natijalarni ko‘rsatadi"
            ] * 4)
    return data


class PresentationContentRepairTests(unittest.TestCase):
    @patch("presentation.generate_content_with_retry")
    @patch("presentation.genai.Client")
    def test_valid_25_slide_content_passes_without_repair(self, client_mock, generate_mock):
        generated = valid_content_25()
        generate_mock.return_value = SimpleNamespace(
            text=json.dumps(generated, ensure_ascii=False)
        )

        result = generate_slide_content("test-key", "Raqamli iqtisodiyot", "", "", 25)

        self.assertEqual(generate_mock.call_count, 1)
        self.assertTrue(validate_slide_content(result, 25)["valid"])
        self.assertEqual(result["REJA_1_MATN_4"], generated["REJA_1_MATN_4"])
        self.assertEqual(result["REJA_5_MATN_4"], "")

    @patch("presentation.generate_content_with_retry")
    @patch("presentation.genai.Client")
    def test_missing_required_fields_are_repaired(self, client_mock, generate_mock):
        generate_mock.side_effect = [
            SimpleNamespace(text=json.dumps({"KIRISH_MATNI": "yetarli emas"})),
            SimpleNamespace(text=json.dumps(valid_content(), ensure_ascii=False)),
        ]
        result = generate_slide_content("test-key", "Axborot tizimlari", "", "", 10)
        self.assertEqual(generate_mock.call_count, 2)
        repair_prompt = generate_mock.call_args_list[1].kwargs["contents"]
        self.assertIn("yetarli emas", repair_prompt)
        self.assertTrue(validate_slide_content(result, 10)["valid"])

    @patch("presentation.generate_content_with_retry")
    @patch("presentation.genai.Client")
    def test_malformed_initial_json_is_repaired(self, client_mock, generate_mock):
        generate_mock.side_effect = [
            SimpleNamespace(text="Bu JSON emas"),
            SimpleNamespace(text=json.dumps(valid_content(), ensure_ascii=False)),
        ]
        result = generate_slide_content("test-key", "Dasturlash", "", "", 10)
        self.assertEqual(generate_mock.call_count, 2)
        repair_prompt = generate_mock.call_args_list[1].kwargs["contents"]
        self.assertIn("Bu JSON emas", repair_prompt)
        self.assertTrue(validate_slide_content(result, 10)["valid"])

    @patch("presentation.generate_content_with_retry")
    @patch("presentation.genai.Client")
    def test_invalid_initial_content_is_repaired(self, client_mock, generate_mock):
        initial = valid_content()
        initial["REJA_1_MATN"] = "Juda qisqa matn"
        repaired = valid_content()
        generate_mock.side_effect = [
            SimpleNamespace(text=json.dumps(initial, ensure_ascii=False)),
            SimpleNamespace(text=json.dumps(repaired, ensure_ascii=False)),
        ]

        result = generate_slide_content("test-key", "Axborot texnologiyalari", "", "", 10)

        self.assertEqual(generate_mock.call_count, 2)
        repair_prompt = generate_mock.call_args_list[1].kwargs["contents"]
        self.assertIn("Juda qisqa matn", repair_prompt)
        self.assertEqual(result["REJA_1_MATN"], repaired["REJA_1_MATN"])
        self.assertTrue(validate_slide_content(result, 10)["valid"])
        self.assertEqual(result["MAVZU"], "Axborot texnologiyalari")


    @patch("presentation.generate_content_with_retry")
    @patch("presentation.genai.Client")
    def test_valid_15_slide_content_passes_without_repair(self, client_mock, generate_mock):
        generated = valid_content_15()
        generate_mock.return_value = SimpleNamespace(
            text=json.dumps(generated, ensure_ascii=False)
        )

        result = generate_slide_content("test-key", "Sun'iy intellekt", "", "", 15)

        self.assertEqual(generate_mock.call_count, 1)
        self.assertEqual(result["REJA_5_MATN_2"], "")
        self.assertTrue(validate_slide_content(result, 15)["valid"])

    @patch("presentation.generate_content_with_retry")
    @patch("presentation.genai.Client")
    def test_invalid_15_slide_content_is_repaired(self, client_mock, generate_mock):
        initial = valid_content_15()
        initial["REJA_2_MATN_2"] = ""
        repaired = valid_content_15()
        generate_mock.side_effect = [
            SimpleNamespace(text=json.dumps(initial, ensure_ascii=False)),
            SimpleNamespace(text=json.dumps(repaired, ensure_ascii=False)),
        ]

        result = generate_slide_content("test-key", "Axborot xavfsizligi", "", "", 15)

        self.assertEqual(generate_mock.call_count, 2)
        self.assertTrue(validate_slide_content(result, 15)["valid"])
        self.assertTrue(result["REJA_2_MATN_2"])


if __name__ == "__main__":
    unittest.main()
