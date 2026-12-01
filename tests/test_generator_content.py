import unittest

from src.generator.content import validate_presentation


def make_presentation(count):
    body_count = count - 6
    kinds = (
        ["title", "plan", "introduction"]
        + ["content"] * body_count
        + ["conclusion", "references", "thanks"]
    )

    slides = []
    for number, kind in enumerate(kinds, start=1):
        content = ["Mazmuniy fikr 1", "Mazmuniy fikr 2"]
        if kind == "plan":
            content = ["Birinchi", "Ikkinchi", "Uchinchi"]
        if kind == "references":
            content = [
                "Ishonchli manba 1",
                "Ishonchli manba 2",
                "Ishonchli manba 3",
            ]
        if kind == "thanks":
            content = ["E'tiboringiz uchun rahmat!"]

        slides.append({
            "number": number,
            "kind": kind,
            "title": f"Slayd {number}",
            "content": content,
            "notes": "",
        })

    return {
        "title": "Sinov taqdimoti",
        "subtitle": "Sinov izohi",
        "language": "O'zbek",
        "outline": ["Birinchi", "Ikkinchi", "Uchinchi"],
        "slides": slides,
    }


class PresentationValidationTests(unittest.TestCase):

    def test_valid_10_slides(self):
        result = validate_presentation(make_presentation(10), 10)
        self.assertEqual(len(result["slides"]), 10)

    def test_valid_15_slides(self):
        result = validate_presentation(make_presentation(15), 15)
        self.assertEqual(len(result["slides"]), 15)

    def test_valid_25_slides(self):
        result = validate_presentation(make_presentation(25), 25)
        self.assertEqual(len(result["slides"]), 25)

    def test_wrong_slide_count(self):
        with self.assertRaises(ValueError):
            validate_presentation(make_presentation(10), 15)

    def test_slide_count_above_25_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_presentation(make_presentation(26), 26)

    def test_conclusion_before_references(self):
        data = make_presentation(10)
        data["slides"][7]["kind"] = "references"

        with self.assertRaises(ValueError):
            validate_presentation(data, 10)

    def test_exactly_three_outline_items(self):
        data = make_presentation(10)
        data["outline"].append("To'rtinchi")

        with self.assertRaises(ValueError):
            validate_presentation(data, 10)

    def test_plan_slide_has_exactly_three_items(self):
        data = make_presentation(10)
        data["slides"][1]["content"] = ["Birinchi", "Ikkinchi"]

        with self.assertRaises(ValueError):
            validate_presentation(data, 10)

    def test_references_need_at_least_three_sources(self):
        data = make_presentation(10)
        data["slides"][-2]["content"] = ["Bitta", "Ikkita"]

        with self.assertRaises(ValueError):
            validate_presentation(data, 10)

    def test_plan_items_must_match_outline(self):
        data = make_presentation(10)
        data["slides"][1]["content"][0] = "Boshqa reja"

        with self.assertRaises(ValueError):
            validate_presentation(data, 10)

    def test_references_must_be_distinct(self):
        data = make_presentation(10)
        data["slides"][-2]["content"] = ["Bir manba", "Bir manba", "Yana bir manba"]

        with self.assertRaises(ValueError):
            validate_presentation(data, 10)

    def test_thanks_slide_must_contain_required_phrase(self):
        data = make_presentation(10)
        data["slides"][-1]["content"] = ["Xayr"]

        with self.assertRaises(ValueError):
            validate_presentation(data, 10)

    def test_subtitle_is_required(self):
        data = make_presentation(10)
        data["subtitle"] = "   "

        with self.assertRaises(ValueError):
            validate_presentation(data, 10)

    def test_notes_must_be_text(self):
        data = make_presentation(10)
        data["slides"][3]["notes"] = None

        with self.assertRaises(ValueError):
            validate_presentation(data, 10)

    def test_empty_slide_content_is_rejected(self):
        data = make_presentation(10)
        data["slides"][3]["content"] = []

        with self.assertRaises(ValueError):
            validate_presentation(data, 10)


if __name__ == "__main__":
    unittest.main()
