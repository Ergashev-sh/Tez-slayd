"""Integration tests for native editable PowerPoint export."""
import asyncio
import io
import time
import tracemalloc
import unittest
import zipfile
from types import SimpleNamespace

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import MSO_AUTO_SIZE

from src.export.browser import export_deck
from src.export.pptx_native import SLIDE_H, SLIDE_W, _theme_palette, build_editable_pptx
from src.templates.builtin import _THEMES, get_theme


class EditablePowerPointExportTests(unittest.TestCase):
    def _outline(self):
        slides = [
            SimpleNamespace(
                title=f"Slayd {index}",
                bullets=["Birinchi asosiy fikr", "Ikkinchi asosiy fikr"],
                visual_type="content",
                rows=[],
                comparison_sides=[],
                steps=[],
                values=[],
                quote="",
                attribution="",
                image_alt="",
            )
            for index in range(1, 11)
        ]
        slides[3].visual_type = "table"
        slides[3].rows = [
            ["Ko'rsatkich", "Qiymat"],
            ["A", "10"],
            ["B", "20"],
        ]
        slides[4].visual_type = "chart"
        slides[4].values = [
            {"label": "A", "value": 10},
            {"label": "B", "value": 20},
        ]
        slides[5].visual_type = "comparison"
        slides[5].comparison_sides = [
            {"title": "Birinchi", "bullets": ["Afzallik 1", "Afzallik 2"]},
            {"title": "Ikkinchi", "bullets": ["Afzallik 3", "Afzallik 4"]},
        ]
        return SimpleNamespace(
            topic="Tahrirlash mumkin bo'lgan taqdimot",
            slide_count=10,
            slides=slides,
        )

    def test_exports_ten_slide_native_editable_pptx_without_pdf(self):
        deck = asyncio.run(export_deck(self._outline(), "academic-blue"))
        self.assertEqual(deck.slide_count, 10)
        self.assertEqual(deck.theme, "academic-blue")
        self.assertTrue(deck.pptx.startswith(b"PK"))

        presentation = Presentation(io.BytesIO(deck.pptx))
        self.assertEqual(len(presentation.slides), 10)

        first_slide_text = " ".join(
            shape.text for shape in presentation.slides[0].shapes if shape.has_text_frame
        )
        self.assertIn("Slayd 1", first_slide_text)
        self.assertIn("Tahrirlash mumkin", first_slide_text)
        for slide in presentation.slides:
            for shape in slide.shapes:
                if shape.has_text_frame and shape.text_frame.text.strip():
                    self.assertEqual(
                        shape.text_frame.auto_size,
                        MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE,
                    )

        content_slide_text = " ".join(
            shape.text for shape in presentation.slides[6].shapes if shape.has_text_frame
        )
        self.assertIn("Birinchi asosiy fikr", content_slide_text)

        picture_shapes = [
            shape for slide in presentation.slides for shape in slide.shapes
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE
        ]
        self.assertEqual(picture_shapes, [])

    def test_native_palette_is_an_exact_adapter_of_catalog_tokens(self):
        mapping = {
            "bg": "bg_canvas",
            "accent": "accent",
            "text": "text_primary",
            "muted": "text_muted",
            "card": "bg_card",
            "card_alt": "bg_card_alt",
            "border": "border",
            "font_family": "font_family",
            "radius": "radius",
        }
        for theme_id in _THEMES:
            with self.subTest(theme=theme_id):
                tokens = get_theme(theme_id)
                palette = _theme_palette(theme_id)
                self.assertEqual(
                    {key: palette[key] for key in mapping},
                    {key: tokens[value] for key, value in mapping.items()},
                )

    def test_native_pptx_canvas_colors_match_all_catalog_themes(self):
        slides = [{"role": "content", "title": "Test", "bullets": ["Matn"]} for _ in range(10)]
        for theme_id in _THEMES:
            with self.subTest(theme=theme_id):
                pptx_bytes = build_editable_pptx(slides, theme_id, "Theme parity")
                presentation = Presentation(io.BytesIO(pptx_bytes))
                actual = str(presentation.slides[0].background.fill.fore_color.rgb)
                self.assertEqual(actual, get_theme(theme_id)["bg_canvas"])

    def test_unknown_theme_fails_closed_in_native_export(self):
        slides = [{"role": "content", "title": "Test", "bullets": ["Matn"]} for _ in range(10)]
        with self.assertRaisesRegex(ValueError, "Noma"):
            build_editable_pptx(slides, "unknown-theme", "Theme parity")

    def test_table_is_a_native_editable_powerpoint_table(self):
        deck = asyncio.run(export_deck(self._outline(), "business-pro"))
        presentation = Presentation(io.BytesIO(deck.pptx))
        table_slide = presentation.slides[3]
        tables = [shape.table for shape in table_slide.shapes if shape.has_table]
        self.assertEqual(len(tables), 1)
        self.assertEqual(tables[0].cell(1, 0).text, "A")
        self.assertEqual(tables[0].cell(2, 1).text, "20")
        self.assertEqual(
            tables[0].cell(1, 0).text_frame.auto_size,
            MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE,
        )

    def test_chart_and_comparison_are_editable_shapes_and_text(self):
        deck = asyncio.run(export_deck(self._outline(), "royal-indigo"))
        presentation = Presentation(io.BytesIO(deck.pptx))

        chart_slide = presentation.slides[4]
        chart_text = " ".join(
            shape.text for shape in chart_slide.shapes if shape.has_text_frame
        )
        self.assertIn("A", chart_text)
        self.assertIn("20", chart_text)
        self.assertGreaterEqual(len(chart_slide.shapes), 8)

        comparison_slide = presentation.slides[5]
        comparison_text = " ".join(
            shape.text for shape in comparison_slide.shapes if shape.has_text_frame
        )
        self.assertIn("Birinchi", comparison_text)
        self.assertIn("Ikkinchi", comparison_text)



    def test_structural_quality_report_is_returned_with_export(self):
        deck = asyncio.run(export_deck(self._outline(), "academic-blue"))
        report = deck.quality_report
        self.assertIsInstance(report, dict)
        self.assertEqual(report["slides_checked"], 10)
        self.assertEqual(report["out_of_bounds_shapes"], 0)
        self.assertIn("text_overflows", report)
        self.assertIn("min_font_violations", report)

    def test_all_fifteen_archetypes_render_as_native_editable_objects(self):
        archetypes = [
            "title", "agenda", "introduction", "single_focus", "two_column",
            "comparison", "process", "timeline", "data_table", "chart",
            "visual_story", "quote", "conclusion", "references", "thanks",
        ]
        slides = []
        for index in range(10):
            archetype = archetypes[index] if index < len(archetypes) else "single_focus"
            slides.append({
                "role": "title" if archetype == "title" else "thanks" if archetype == "thanks" else "content",
                "title": f"{archetype} title",
                "body": "Native editable body content for the selected layout.",
                "bullets": ["First point", "Second point", "Third point", "Fourth point"],
                "selected_archetype": archetype,
                "layout_plan": {"selected_archetype": archetype},
                "comparison_sides": [
                    {"title": "Left", "body": "Left content", "bullets": ["One"]},
                    {"title": "Right", "body": "Right content", "bullets": ["Two"]},
                ],
                "steps": [{"title": "Step 1", "body": "First"}, {"title": "Step 2", "body": "Second"}],
                "rows": [["Name", "Value"], ["A", "10"], ["B", "20"]],
                "values": [{"label": "A", "value": 10}, {"label": "B", "value": 20}],
                "quote": "A short editable quotation.",
                "attribution": "Author",
                "image_alt": "Native vector illustration",
            })
        # Build separate 10-slide fixture decks so every archetype is exercised.
        for archetype in archetypes:
            fixture = [dict(item) for item in slides]
            fixture[3]["selected_archetype"] = archetype
            fixture[3]["layout_plan"] = {"selected_archetype": archetype}
            pptx_bytes = build_editable_pptx(fixture, "tech-cyan", "Archetype parity")
            presentation = Presentation(io.BytesIO(pptx_bytes))
            self.assertGreater(len(presentation.slides[3].shapes), 0)
            self.assertTrue(all(
                shape.shape_type != MSO_SHAPE_TYPE.PICTURE
                for slide in presentation.slides for shape in slide.shapes
            ))

    def test_export_integrity_bounds_and_resource_budget_for_10_15_25_slides(self):
        themes = list(_THEMES)
        for count, density in ((10, "sparse"), (10, "dense"), (15, "sparse"), (15, "dense"), (25, "sparse"), (25, "dense")):
            slides = []
            for index in range(count):
                text = "Short point." if density == "sparse" else (
                    "Detailed explanatory content describing the concept, evidence, method, result, and implication. " * 5
                )
                slides.append({
                    "role": "content", "title": f"Slide {index + 1}",
                    "body": text if density == "dense" else "Short body.",
                    "bullets": [text] * (2 if density == "sparse" else 8),
                    "selected_archetype": "single_focus" if index % 2 else "agenda",
                    "layout_plan": {"selected_archetype": "single_focus" if index % 2 else "agenda"},
                })
            theme = themes[(count + (density == "dense")) % len(themes)]
            tracemalloc.start()
            started = time.perf_counter()
            pptx_bytes, report = build_editable_pptx(
                slides, theme, "Resource benchmark", return_quality_report=True
            )
            elapsed = time.perf_counter() - started
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            self.assertLess(peak, 60 * 1024 * 1024, f"peak allocation {peak} bytes")
            self.assertLess(elapsed, 20.0, f"export took {elapsed:.2f}s")
            with zipfile.ZipFile(io.BytesIO(pptx_bytes)) as archive:
                self.assertIsNone(archive.testzip())
                slide_xml = [name for name in archive.namelist()
                             if name.startswith("ppt/slides/slide") and name.endswith(".xml")]
                self.assertEqual(len(slide_xml), count)
                for name in slide_xml:
                    self.assertNotIn("<p:pic>", archive.read(name).decode("utf-8"))
            presentation = Presentation(io.BytesIO(pptx_bytes))
            self.assertEqual(len(presentation.slides), count)
            self.assertEqual(presentation.slide_width, SLIDE_W)
            self.assertEqual(presentation.slide_height, SLIDE_H)
            for slide in presentation.slides:
                for shape in slide.shapes:
                    self.assertGreaterEqual(shape.left, 0, shape.name)
                    self.assertGreaterEqual(shape.top, 0, shape.name)
                    self.assertLessEqual(shape.left + shape.width, SLIDE_W, shape.name)
                    self.assertLessEqual(shape.top + shape.height, SLIDE_H, shape.name)
                    if shape.has_text_frame:
                        self.assertEqual(shape.text_frame.auto_size, MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE)
            self.assertEqual(report["out_of_bounds_shapes"], 0)

        # Measure the requested 10/15/25-slide production budget without
        # tracemalloc overhead. Dense cases remain covered above for memory,
        # integrity, bounds, and the unchanged per-export 20s ceiling.
        combined_export_elapsed = 0.0
        for count in (10, 15, 25):
            slides = []
            text = (
                "Detailed explanatory content describing the concept, evidence, "
                "method, result, and implication. " * 5
            )
            for index in range(count):
                slides.append({
                    "role": "content", "title": f"Slide {index + 1}",
                    "body": text,
                    "bullets": [text] * 8,
                    "selected_archetype": "single_focus" if index % 2 else "agenda",
                    "layout_plan": {"selected_archetype": "single_focus" if index % 2 else "agenda"},
                })
            theme = themes[(count + 1) % len(themes)]
            started = time.perf_counter()
            pptx_bytes = build_editable_pptx(slides, theme, "Timed export benchmark")
            elapsed = time.perf_counter() - started
            combined_export_elapsed += elapsed
            self.assertTrue(pptx_bytes.startswith(b"PK"))
            self.assertLess(elapsed, 20.0, f"{count}-slide export took {elapsed:.2f}s")

        self.assertLess(
            combined_export_elapsed, 10.0,
            f"combined 10/15/25-slide exports took {combined_export_elapsed:.2f}s",
        )


    def test_native_export_rejects_layout_id_archetype_mismatch(self):
        slides = [{"role": "content", "title": "Layout", "bullets": ["Content"]} for _ in range(10)]
        slides[3]["selected_archetype"] = "chart"
        slides[3]["layout_id"] = "academic-blue:agenda:v1"
        with self.assertRaisesRegex(ValueError, "layout_id"):
            build_editable_pptx(slides, "academic-blue", "Invalid layout contract")

if __name__ == "__main__":
    unittest.main()
