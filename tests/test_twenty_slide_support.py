"""Regression coverage for the 20-slide presentation format."""
import asyncio
import unittest
from io import BytesIO
from unittest.mock import AsyncMock, patch

from pptx import Presentation
from pptx.util import Inches

import bot
from content_quality import validate_slide_content
from design_system import build_design_system
from presentation import build_presentation


def make_20_slide_content():
    data = {
        "KIRISH_MATNI": " ".join(["Kirish mavzuning dolzarbligi maqsadi vazifalari va amaliy ahamiyatini izohlaydi"] * 4),
        "XULOSA": " ".join(["Xulosa taqdimot natijalarini umumlashtirib asosiy ilmiy va amaliy fikrlarni mustahkamlaydi"] * 4),
        "ADABIYOTLAR": "1. Birinchi rasmiy manba\n2. Ikkinchi ilmiy manba\n3. Uchinchi o‘quv manba\n4. To‘rtinchi manba",
    }
    for plan in range(1, 6):
        data[f"REJA_{plan}"] = f"{plan}-reja"
        data[f"REJA_{plan}_SARLAVHA"] = f"Mustaqil mavzu {plan}"
        for part in (("", "_2", "_3") if plan <= 4 else ("", "_2")):
            data[f"REJA_{plan}_MATN{part}"] = " ".join([
                f"{plan}-reja {part or 'birinchi'} qismida mavzuning nazariy asoslari tahlil qilinadi",
                "muhim tushunchalar dalillar misollar va amaliy natijalar batafsil yoritiladi",
            ] * 3)
    return data


class TwentySlideSupportTests(unittest.TestCase):
    def test_design_sequence_has_fifteen_body_slides_and_fixed_ending(self):
        result = build_design_system({"slides": []}, 20)
        roles = [item["role"] for item in result["fixed_sequence"]]
        self.assertEqual(len(roles), 20)
        self.assertEqual(roles[:3], ["title", "agenda", "introduction"])
        self.assertEqual(roles.count("content"), 14)
        self.assertEqual(roles[-3:], ["conclusion", "references", "thanks"])

    def test_content_validator_accepts_four_triple_parts_and_one_double_part(self):
        report = validate_slide_content(make_20_slide_content(), 20)
        self.assertTrue(report["valid"])
        self.assertEqual(report["body_slide_count"], 14)

    def test_pptx_builder_exports_twenty_slides_without_losing_order(self):
        source = Presentation()
        for number in range(1, 21):
            slide = source.slides.add_slide(source.slide_layouts[6])
            shape = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(7), Inches(1))
            shape.text = f"Source {number} {{{{MAVZU}}}}"
        template = BytesIO()
        source.save(template)
        order = list(range(1, 21))
        output = build_presentation(
            template.getvalue(), {"MAVZU": "20 slaydli sinov"},
            20, slide_order=order,
        )
        generated = Presentation(BytesIO(output))
        self.assertEqual(len(generated.slides), 20)
        self.assertEqual(
            [int(slide.shapes[0].text.split()[1]) for slide in generated.slides],
            order,
        )

    def test_user_flow_accepts_twenty_slides(self):
        async def run():
            callback = AsyncMock()
            callback.data = "slides:20"
            callback.message.answer = AsyncMock()
            state = AsyncMock()
            with patch.object(bot, "template_keyboard", return_value="templates"):
                await bot.choose_slide_count(callback, state)
            state.update_data.assert_awaited_once_with(slide_count=20)
            state.set_state.assert_awaited_once_with(bot.PresentationForm.template)
            self.assertIn("20 ta slayd tanlandi.", callback.message.answer.await_args.args[0])
        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
