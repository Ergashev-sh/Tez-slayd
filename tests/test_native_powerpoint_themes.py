"""Tests for the 15 Maximalism PowerPoint variants and slide-count layouts."""
import unittest
from io import BytesIO
from pptx import Presentation
from pptx.enum.text import MSO_AUTO_SIZE
from presentation import build_presentation
from src.templates.pptx_themes import THEMES, build_theme_template

def iter_text(presentation):
    for slide in presentation.slides:
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False):
                yield shape.text
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    for cell in row.cells:
                        yield cell.text
            if getattr(shape, "shape_type", None) == 6:
                for child in shape.shapes:
                    if getattr(child, "has_text_frame", False):
                        yield child.text

class NativePowerPointThemeTests(unittest.TestCase):
    def test_all_legacy_theme_codes_generate_editable_ten_slide_templates(self):
        self.assertEqual(len(THEMES), 15)  # Legacy identifiers remain accepted internally.
        for theme in THEMES:
            with self.subTest(theme=theme):
                presentation = Presentation(BytesIO(build_theme_template(theme, 10)))
                self.assertEqual(len(presentation.slides), 10)
                self.assertGreater(len(presentation.slides[0].shapes), 2)
                self.assertTrue(any("{{MAVZU}}" in value for value in iter_text(presentation)))

    def test_all_native_content_text_boxes_use_powerpoint_text_fit(self):
        for theme in THEMES:
            with self.subTest(theme=theme):
                presentation = Presentation(BytesIO(build_theme_template(theme, 10)))
                content_shapes = [
                    shape
                    for slide in presentation.slides
                    for shape in slide.shapes
                    if getattr(shape, "has_text_frame", False)
                    and shape.text_frame.text.strip()
                ]
                self.assertTrue(content_shapes)
                self.assertTrue(all(
                    shape.text_frame.auto_size == MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
                    for shape in content_shapes
                ))

    def test_all_slide_counts_export_and_replace_all_markers(self):
        replacements = {
            "MAVZU": "Sun’iy intellekt va ta’lim", "ISM_FAMILYA": "Talaba Ismi",
            "GURUH": "105-guruh", "KIRISH_MATNI": "Kirish matni",
            "XULOSA": "Yakuniy xulosa",
            "ADABIYOTLAR": "1. Rasmiy manba\n2. Ilmiy adabiyot",
        }
        for plan in range(1, 6):
            replacements[f"REJA_{plan}"] = f"{plan}-reja"
            replacements[f"REJA_{plan}_SARLAVHA"] = f"{plan}-reja sarlavhasi"
            replacements[f"REJA_{plan}_MATN"] = f"{plan}-reja asosiy matni"
            replacements[f"REJA_{plan}_MATN_2"] = f"{plan}-reja ikkinchi qism"
            replacements[f"REJA_{plan}_MATN_3"] = f"{plan}-reja uchinchi qism"
            replacements[f"REJA_{plan}_MATN_4"] = f"{plan}-reja to‘rtinchi qism"
        for count in range(10, 26):
            with self.subTest(slide_count=count):
                result = build_presentation(build_theme_template("professional", count), replacements, count)
                output = Presentation(BytesIO(result))
                self.assertEqual(len(output.slides), count)
                self.assertFalse(any("{{" in value for value in iter_text(output)))
                self.assertIn("E’tiboringiz uchun rahmat", "\n".join(iter_text(output)))

    def test_long_uzbek_text_is_preserved_inside_autofit_boxes(self):
        long_title = "O‘zbekiston ta’lim tizimida sun’iy intellekt texnologiyalaridan foydalanishning istiqbollari va amaliy imkoniyatlari " * 2
        long_intro = "Ta’lim jarayonida raqamli texnologiyalarni qo‘llash bilim olish samaradorligini oshiradi. " * 18
        replacements = {
            "MAVZU": long_title,
            "ISM_FAMILYA": "Shoxruh Mirzo",
            "GURUH": "105-guruh",
            "KIRISH_MATNI": long_intro,
            "XULOSA": long_intro,
            "ADABIYOTLAR": "1. O‘zbekiston Respublikasi qonunchilik ma’lumotlari milliy bazasi\n2. UNESCO rasmiy materiallari\n3. Ilmiy maqolalar to‘plami",
        }
        for plan in range(1, 6):
            replacements[f"REJA_{plan}"] = f"{plan}-reja"
            replacements[f"REJA_{plan}_SARLAVHA"] = f"{plan}-reja sarlavhasi"
            replacements[f"REJA_{plan}_MATN"] = long_intro
            replacements[f"REJA_{plan}_MATN_2"] = long_intro
            replacements[f"REJA_{plan}_MATN_3"] = long_intro
            replacements[f"REJA_{plan}_MATN_4"] = long_intro
        for count in (10, 15, 20, 25):
            with self.subTest(slide_count=count):
                output = Presentation(BytesIO(build_presentation(
                    build_theme_template("academic", count), replacements, count
                )))
                all_text = "\n".join(iter_text(output))
                self.assertIn(long_title, all_text)
                self.assertIn(long_intro, all_text)
                self.assertFalse(any("{{" in value for value in iter_text(output)))
                for slide in output.slides:
                    for shape in slide.shapes:
                        if getattr(shape, "has_text_frame", False) and shape.text:
                            self.assertEqual(
                                shape.text_frame.auto_size,
                                MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE,
                            )

    def test_all_themes_keep_text_shapes_inside_the_16_by_9_canvas(self):
        for theme in THEMES:
            for count in (10, 15, 20, 25):
                with self.subTest(theme=theme, slide_count=count):
                    presentation = Presentation(BytesIO(build_theme_template(theme, count)))
                    width = presentation.slide_width
                    height = presentation.slide_height
                    self.assertAlmostEqual(width / height, 16 / 9, places=3)
                    for slide in presentation.slides:
                        for shape in slide.shapes:
                            if (not getattr(shape, "has_text_frame", False)
                                    or not shape.text_frame.text.strip()):
                                continue
                            self.assertGreaterEqual(shape.left, 0)
                            self.assertGreaterEqual(shape.top, 0)
                            self.assertLessEqual(shape.left + shape.width, width)
                            self.assertLessEqual(shape.top + shape.height, height)

    def test_bot_theme_picker_exposes_one_maximalism_theme(self):
        import bot
        keyboard = bot.theme_keyboard()
        theme_buttons = [
            button
            for row in keyboard.inline_keyboard
            for button in row
            if button.callback_data and button.callback_data.startswith("theme:")
        ]
        self.assertEqual(len(theme_buttons), 1)
        self.assertEqual(
            {button.callback_data.split(":", 1)[1] for button in theme_buttons},
            {"academic"},
        )

    def test_theme_callback_saves_selection_before_topic_step(self):
        import asyncio
        from unittest.mock import AsyncMock
        from bot import PresentationForm, choose_builtin_theme

        async def run():
            callback = AsyncMock()
            callback.data = "theme:academic"
            callback.message.answer = AsyncMock()
            state = AsyncMock()
            await choose_builtin_theme(callback, state)
            state.update_data.assert_awaited_once_with(
                template_code="standard",
                template_name="Standart · Academic Editorial",
                theme_code="academic",
                template_id=None,
            )
            state.set_state.assert_awaited_once_with(PresentationForm.topic)
            self.assertIn("Academic Editorial", callback.message.answer.await_args.args[0])

        asyncio.run(run())

    def test_all_legacy_theme_codes_have_distinct_maximalism_palettes(self):
        self.assertEqual(len({details[1:5] for details in THEMES.values()}), 15)
        self.assertEqual(len({details[0] for details in THEMES.values()}), 15)

    def test_unknown_theme_and_invalid_slide_count_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Noma’lum dizayn"):
            build_theme_template("unknown", 10)
        with self.assertRaisesRegex(ValueError, "10 dan 25"):
            build_theme_template("academic", 26)

if __name__ == "__main__":
    unittest.main()
