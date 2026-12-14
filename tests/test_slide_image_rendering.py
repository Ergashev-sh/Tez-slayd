from __future__ import annotations

import base64
import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from pptx import Presentation

from src.export.pptx_native import _add_picture_cover
from src.export.presenton_layout_renderer import _render_image
from src.templates.slide_renderer import _render_slide


class SlideImageRenderingTests(unittest.TestCase):
    def _make_image(self, path: Path) -> None:
        Image.new("RGB", (1600, 900), "steelblue").save(path, format="JPEG")

    def test_native_picture_uses_center_crop_instead_of_stretching(self):
        with tempfile.TemporaryDirectory() as directory:
            image_path = Path(directory) / "wide.jpg"
            self._make_image(image_path)
            presentation = Presentation()
            slide = presentation.slides.add_slide(presentation.slide_layouts[6])
            picture = _add_picture_cover(slide, str(image_path), 1, 1, 4, 4)
            self.assertIsNotNone(picture)
            self.assertGreater(picture.crop_left, 0)
            self.assertAlmostEqual(picture.crop_left, picture.crop_right, places=4)
            self.assertEqual(picture.width, 4 * 914400)
            self.assertEqual(picture.height, 4 * 914400)
            data_uri = "data:image/jpeg;base64," + base64.b64encode(image_path.read_bytes()).decode("ascii")
            embedded = _add_picture_cover(slide, data_uri, 6, 1, 4, 4)
            self.assertIsNotNone(embedded)

    def test_presenton_image_component_uses_order_asset(self):
        with tempfile.TemporaryDirectory() as directory:
            image_path = Path(directory) / "slide.jpg"
            self._make_image(image_path)
            presentation = Presentation()
            slide = presentation.slides.add_slide(presentation.slide_layouts[6])
            picture = _render_image(
                slide,
                {"position": {"x": 100, "y": 80}, "size": {"width": 500, "height": 280}},
                "academic-blue",
                {"image_path": str(image_path)},
            )
            self.assertIsNotNone(picture)
            self.assertEqual(len(slide.shapes), 1)

    def test_html_preview_does_not_inject_image_without_layout_slot(self):
        data_uri = "data:image/jpeg;base64," + "b" * 32
        html = _render_slide(
            {"role": "content", "title": "Oddiy kontent", "bullets": ["Matn saqlanadi."], "image_url": data_uri},
            4,
            "academic-blue",
            {"selected_archetype": "single_focus"},
        )
        self.assertIn("Oddiy kontent", html)
        self.assertNotIn(data_uri, html)

    def test_html_preview_renders_gamma_cards_without_an_image_placeholder(self):
        html = _render_slide(
            {
                "role": "content",
                "title": "Tizimning asosiy qismlari",
                "cards": [
                    {"icon": "📊", "heading": "Ma’lumotlar bazasi", "body": "Ma’lumotlar bazasi so‘rovlarni tartiblaydi va indekslar yordamida kerakli yozuvlarni tez topishga imkon beradi."},
                    {"icon": "⚙️", "heading": "Qayta ishlash", "body": "Server so‘rovni qabul qiladi, qoidalarni tekshiradi va natijani yagona formatda xavfsiz tarzda qaytaradi."},
                    {"icon": "🔒", "heading": "Kirish nazorati", "body": "Ruxsatlar foydalanuvchi rolini tekshiradi, maxfiy yozuvlarni himoyalaydi va ruxsatsiz amallarni bajarilishidan oldin to‘xtatadi."},
                ],
            },
            4,
            "academic-blue",
            {"selected_archetype": "two_column"},
        )
        self.assertIn("gamma-card-grid", html)
        self.assertIn("Ma’lumotlar bazasi", html)
        self.assertNotIn("image-placeholder", html)

    def test_missing_optional_image_falls_back_to_slide_content(self):
        html = _render_slide(
            {
                "role": "image",
                "intent": "visual_story",
                "title": "Rasm mavjud emas",
                "bullets": ["Matnli izoh saqlanadi."],
                "image_alt": "Modern laboratory",
            },
            5,
            "academic-blue",
            {"selected_archetype": "visual_story"},
        )
        self.assertIn("Matnli izoh saqlanadi.", html)
        self.assertNotIn("image-placeholder", html)


    def test_html_preview_renders_three_large_stat_tiles(self):
        html = _render_slide(
            {
                "role": "chart",
                "title": "Asosiy ko‘rsatkichlar",
                "gamma_layout_type": "big_stats",
                "values": [
                    {"label": "Samaradorlik", "value": 87, "unit": "%"},
                    {"label": "Tezlik", "value": 3.5, "unit": "x"},
                    {"label": "Uzluksizlik", "value": 24, "unit": "/7"},
                ],
            },
            6,
            "academic-blue",
            {"selected_archetype": "chart"},
        )
        self.assertIn("gamma-stat-grid", html)
        self.assertIn("87%", html)
        self.assertIn("3.5x", html)
        self.assertIn("24/7", html)

    def test_html_preview_renders_split_image_and_supporting_cards(self):
        data_uri = "data:image/jpeg;base64," + "c" * 64
        html = _render_slide(
            {
                "role": "image",
                "title": "Laboratoriya jarayoni",
                "gamma_layout_type": "split_image_text",
                "image_url": data_uri,
                "image_alt": "Chemistry laboratory",
                "cards": [
                    {"icon": "🧪", "heading": "Namuna olish", "body": "Mutaxassis namuna tarkibini tekshirish uchun steril idishga kerakli miqdordagi suyuqlikni oladi."},
                    {"icon": "📊", "heading": "Natijani tahlil", "body": "Asboblar o‘lchovlarni qayd etadi, natijalarni standart qiymatlar bilan solishtiradi va og‘ishlarni aniqlaydi."},
                ],
            },
            7,
            "academic-blue",
            {"selected_archetype": "visual_story"},
        )
        self.assertIn("gamma-split-layout", html)
        self.assertIn('src="' + data_uri + '"', html)
        self.assertIn("Namuna olish", html)


    def test_html_preview_keeps_text_and_adds_optional_image(self):
        data_uri = "data:image/jpeg;base64," + "a" * 64
        html = _render_slide(
            {
                "role": "content",
                "title": "Sun'iy intellekt tarmoqlari",
                "bullets": ["Neyron tarmoq ma'lumotdan o'rganadi."],
                "image_url": data_uri,
                "image_alt": "Artificial intelligence network",
            },
            3,
            "academic-blue",
            {"selected_archetype": "visual_story"},
        )
        self.assertIn("Sun&#x27;iy intellekt tarmoqlari", html)
        self.assertIn('src="' + data_uri + '"', html)
        self.assertIn("Neyron tarmoq", html)


if __name__ == "__main__":
    unittest.main()
