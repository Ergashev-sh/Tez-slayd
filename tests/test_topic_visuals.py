"""Regression tests for editable topic-aware PowerPoint visuals."""

import unittest
from io import BytesIO

from pptx import Presentation

from src.templates.pptx_themes import apply_topic_visuals, build_theme_template


class TopicVisualTests(unittest.TestCase):
    def test_builtin_theme_adds_diagrams_and_data_chart_only_from_matching_units(self):
        payload = build_theme_template("professional", 10)
        presentation = Presentation(BytesIO(payload))
        replacements = {
            "REJA_1_MATN": "Aholi soni 25 mln. Hududdagi ko‘rsatkich 40 mln. Umumiy miqdor 60 mln.",
            "REJA_2_MATN": "Jarayon birinchi bosqichda boshlanadi. Keyingi bosqich tahlilni qamrab oladi. Yakuniy bosqich natijani beradi.",
            "REJA_3_MATN": "Taqqoslash ikki yondashuvni ko‘rsatadi. Birinchi usul tez. Ikkinchi usul tejamkor.",
            "REJA_3_MATN_2": "Natijalar ilmiy yondashuvni tasdiqlaydi. Tahlil yangi imkoniyatlarni ko‘rsatadi. Xulosa amaliy ahamiyatga ega.",
        }
        before = [len(presentation.slides[index].shapes) for index in range(3, 7)]
        report = apply_topic_visuals(presentation, replacements, "professional", 10)
        after = [len(presentation.slides[index].shapes) for index in range(3, 7)]

        self.assertEqual(report["added"], 4)
        self.assertGreaterEqual(report["charts"], 1)
        self.assertGreaterEqual(report["diagrams"], 1)
        self.assertTrue(any(getattr(shape, "has_table", False) for shape in presentation.slides[5].shapes))
        self.assertTrue(all(new > old for old, new in zip(before, after)))

        output = BytesIO()
        presentation.save(output)
        reopened = Presentation(BytesIO(output.getvalue()))
        self.assertEqual(len(reopened.slides), 10)

    def test_visual_engine_skips_unknown_theme(self):
        presentation = Presentation(BytesIO(build_theme_template("academic", 10)))
        report = apply_topic_visuals(presentation, {}, "not-a-theme", 10)
        self.assertEqual(report, {"added": 0, "charts": 0, "diagrams": 0})


if __name__ == "__main__":
    unittest.main()
