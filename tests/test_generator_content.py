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
        if kind == "references":
            content = [
                "Ishonchli manba 1",
                "Ishonchli manba 2",
                "Ishonchli manba 3",
            ]

        slides.append({
            "number": number,
            "kind": kind,
            "title": f"Slayd {number}",
            "content": content,
            "notes": "",
        })

    return {
        "title": "Sinov taqdimoti",
        "subtitle": "Sinov",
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

    def test_wrong_slide_count(self):
        with self.assertRaises(ValueError):
            validate_presentation(make_presentation(10), 15)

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


if __name__ == "__main__":
    unittest.main()
