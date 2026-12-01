import base64
import unittest
from io import BytesIO
from zipfile import ZipFile

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from slide_structure import content_field, get_slide_structure
from src.templates.pptx_themes import build_theme_template
from pptx.util import Inches

from presentation import (
    _apply_shape_replacements, _sanitize_template_placements,
    _extract_grounded_chart_values, build_semantic_slide_sequence,
    build_builtin_template_mapping, build_presentation, inspect_template,
)


class TemplateAnalysisTests(unittest.TestCase):
    def make_template(self):
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        title = slide.shapes.add_textbox(Inches(1), Inches(0.5), Inches(5), Inches(0.6))
        title.text = "{{MAVZU}}"
        table = slide.shapes.add_table(2, 2, Inches(1), Inches(2), Inches(6), Inches(2))
        table.table.cell(0, 0).text = "Reja"
        table.table.cell(0, 1).text = "Mazmun"
        table.table.cell(1, 0).text = "1-reja"
        table.table.cell(1, 1).text = "Eski matn"
        output = BytesIO()
        presentation.save(output)
        return output.getvalue()

    def test_inspection_detects_markers_and_table_cells(self):
        info = inspect_template(self.make_template())

        self.assertEqual(info["slide_count"], 1)
        self.assertTrue(info["has_markers"])
        self.assertGreater(info["slide_width"], 0)
        self.assertGreater(info["slide_height"], 0)
        self.assertEqual(len(info["slides"][0]["elements"]), 2)
        self.assertIn("layout", info["slides"][0])
        self.assertTrue(info["slides"][0]["layout"]["text_regions"])
        shapes = info["slides"][0]["shapes"]
        table_info = next(shape for shape in shapes if "table_cells" in shape)
        self.assertEqual(len(table_info["table_cells"]), 4)
        self.assertGreater(table_info["table_cells"][3]["word_capacity"], 0)

    def test_ai_placements_only_target_safe_text_regions_and_table_cells(self):
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        title = slide.shapes.add_textbox(Inches(1), Inches(0.5), Inches(8), Inches(0.7))
        title.text = "Sarlavha"
        table = slide.shapes.add_table(1, 1, Inches(1), Inches(2), Inches(5), Inches(1))
        table.table.cell(0, 0).text = "Jadval"
        footer = slide.shapes.add_textbox(Inches(1), Inches(6.8), Inches(5), Inches(0.4))
        footer.name = "Footer"
        footer.text = "Sana"

        output = BytesIO()
        presentation.save(output)
        info = inspect_template(output.getvalue())
        title_id = title.shape_id
        table_id = table.shape_id
        footer_id = footer.shape_id

        clean = _sanitize_template_placements([
            {"slide": 1, "shape_id": title_id, "text": "Yangi mavzu"},
            {"slide": 1, "shape_id": footer_id, "text": "Footer buzilmasin"},
            {"slide": 1, "shape_id": table_id, "text": "Jadvalni butunlay almashtirma"},
            {"slide": 1, "shape_id": table_id, "cell_row": 0, "cell_column": 0,
             "text": "Yangi jadval katagi"},
            {"slide": "1", "shape_id": title_id, "text": "Noto‘g‘ri ID"},
        ], info, [1])

        self.assertEqual(clean, {
            f"1:{title_id}": "Yangi mavzu",
            f"1:{table_id}:0:0": "Yangi jadval katagi",
        })

    def test_table_cell_mapping_is_applied(self):
        presentation = Presentation(BytesIO(self.make_template()))
        table_shape = next(shape for shape in presentation.slides[0].shapes if shape.has_table)
        _apply_shape_replacements(
            presentation,
            {f"1:{table_shape.shape_id}:1:1": "Yangi mazmun"},
        )

        self.assertEqual(table_shape.table.cell(1, 1).text, "Yangi mazmun")

    def test_build_presentation_keeps_requested_source_slide_order(self):
        source = Presentation()
        for index in range(1, 16):
            slide = source.slides.add_slide(source.slide_layouts[6])
            shape = slide.shapes.add_textbox(
                Inches(1), Inches(1), Inches(7), Inches(1)
            )
            shape.text = f"Manba slayd {index} {{{{MAVZU}}}}"

        template = BytesIO()
        source.save(template)
        requested_order = [15, 1, 2, 3, 4, 5, 6, 7, 8, 9]

        result = build_presentation(
            template.getvalue(),
            {"MAVZU": "Sinov mavzusi"},
            10,
            slide_order=requested_order,
        )
        generated = Presentation(BytesIO(result))

        self.assertEqual(len(generated.slides), 10)
        actual_order = [
            int(slide.shapes[0].text.split()[2])
            for slide in generated.slides
        ]
        self.assertEqual(actual_order, requested_order)
        self.assertTrue(all("{{" not in slide.shapes[0].text for slide in generated.slides))

    def test_build_presentation_rejects_duplicate_source_slide_numbers(self):
        source = Presentation()
        for _ in range(15):
            source.slides.add_slide(source.slide_layouts[6])
        output = BytesIO()
        source.save(output)

        with self.assertRaisesRegex(ValueError, "Tanlangan shablon slaydlari ro‘yxati noto‘g‘ri"):
            build_presentation(
                output.getvalue(), {}, 10,
                slide_order=[1, 2, 3, 4, 5, 6, 7, 8, 9, 9],
            )

    def test_build_presentation_rejects_out_of_range_source_slide(self):
        source = Presentation()
        for _ in range(15):
            source.slides.add_slide(source.slide_layouts[6])
        output = BytesIO()
        source.save(output)

        with self.assertRaisesRegex(ValueError, "Tanlangan shablon slaydlari ro‘yxati noto‘g‘ri"):
            build_presentation(
                output.getvalue(), {}, 10,
                slide_order=[1, 2, 3, 4, 5, 6, 7, 8, 9, 16],
            )

    def test_legacy_15_to_10_default_mapping_is_preserved(self):
        source = Presentation()
        for index in range(1, 16):
            slide = source.slides.add_slide(source.slide_layouts[6])
            shape = slide.shapes.add_textbox(
                Inches(1), Inches(1), Inches(7), Inches(1)
            )
            shape.text = f"Legacy slayd {index}"
        output = BytesIO()
        source.save(output)

        generated = Presentation(BytesIO(build_presentation(
            output.getvalue(), {}, 10
        )))
        self.assertEqual(len(generated.slides), 10)
        self.assertEqual(
            [int(slide.shapes[0].text.split()[2]) for slide in generated.slides],
            [1, 2, 3, 4, 6, 8, 10, 13, 14, 15],
        )

    def test_reordering_preserves_layout_master_and_theme_parts(self):
        source = Presentation()
        layouts = []
        for index in range(10):
            layout = source.slide_layouts[0] if index % 2 == 0 else source.slide_layouts[6]
            slide = source.slides.add_slide(layout)
            layouts.append(slide.slide_layout.name)

        original_width = source.slide_width
        original_height = source.slide_height
        template = BytesIO()
        source.save(template)

        order = [10, 1, 2, 3, 4, 5, 6, 7, 8, 9]
        output = build_presentation(
            template.getvalue(), {}, 10, slide_order=order
        )
        generated = Presentation(BytesIO(output))

        self.assertEqual(
            [slide.slide_layout.name for slide in generated.slides],
            [layouts[number - 1] for number in order],
        )
        self.assertEqual(generated.slide_width, original_width)
        self.assertEqual(generated.slide_height, original_height)

        with ZipFile(BytesIO(output)) as package:
            names = set(package.namelist())
            self.assertIn("ppt/theme/theme1.xml", names)
            self.assertTrue(any(name.startswith("ppt/slideMasters/slideMaster") for name in names))
            self.assertTrue(any(name.startswith("ppt/slideLayouts/slideLayout") for name in names))

    def test_grouped_text_replacement_preserves_font_and_color(self):
        source = Presentation()
        slides = [source.slides.add_slide(source.slide_layouts[6]) for _ in range(10)]
        group = slides[0].shapes.add_group_shape()
        textbox = group.shapes.add_textbox(
            Inches(1), Inches(1), Inches(5), Inches(1)
        )
        run = textbox.text_frame.paragraphs[0].add_run()
        run.text = "{{MAVZU}}"
        run.font.name = "Arial"
        run.font.size = Inches(0.25)
        from pptx.dml.color import RGBColor
        run.font.color.rgb = RGBColor(12, 34, 56)

        template = BytesIO()
        source.save(template)
        output = build_presentation(
            template.getvalue(),
            {"MAVZU": "Yangi mavzu"},
            10,
            slide_order=[10, 1, 2, 3, 4, 5, 6, 7, 8, 9],
        )
        generated = Presentation(BytesIO(output))
        moved_group = next(
            shape for shape in generated.slides[1].shapes
            if shape.shape_type == 6
        )
        moved_text = moved_group.shapes[0]
        moved_run = moved_text.text_frame.paragraphs[0].runs[0]

        self.assertEqual(moved_run.text, "Yangi mavzu")
        self.assertEqual(moved_run.font.name, "Arial")
        self.assertEqual(moved_run.font.size, Inches(0.25))
        self.assertEqual(tuple(moved_run.font.color.rgb), (12, 34, 56))

    def test_build_presentation_does_not_mutate_replacements(self):
        source = Presentation()
        for _ in range(10):
            source.slides.add_slide(source.slide_layouts[6])
        output = BytesIO()
        source.save(output)
        replacements = {"REJA_3_SARLAVHA": "Uchinchi reja", "REJA_3_MATN_2": "Davom"}
        original = dict(replacements)

        build_presentation(output.getvalue(), replacements, 10)

        self.assertEqual(replacements, original)

    def test_reordering_preserves_tables_and_images(self):
        source = Presentation()
        slides = [source.slides.add_slide(source.slide_layouts[6]) for _ in range(10)]
        table = slides[0].shapes.add_table(
            1, 1, Inches(1), Inches(2), Inches(3), Inches(1)
        )
        table.table.cell(0, 0).text = "Jadval saqlansin"
        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jXioAAAAASUVORK5CYII="
        )
        slides[0].shapes.add_picture(BytesIO(png), Inches(5), Inches(2))

        source.slide_width = Inches(13.333)
        source.slide_height = Inches(7.5)
        expected_size = (source.slide_width, source.slide_height)
        output = BytesIO()
        source.save(output)
        result = Presentation(BytesIO(build_presentation(
            output.getvalue(), {}, 10,
            slide_order=[10, 1, 2, 3, 4, 5, 6, 7, 8, 9],
        )))

        self.assertEqual((result.slide_width, result.slide_height), expected_size)
        moved_slide = result.slides[1]
        self.assertTrue(any(shape.has_table for shape in moved_slide.shapes))
        self.assertTrue(any(shape.shape_type == 13 for shape in moved_slide.shapes))
        moved_table = next(shape.table for shape in moved_slide.shapes if shape.has_table)
        self.assertEqual(moved_table.cell(0, 0).text, "Jadval saqlansin")

    def test_build_presentation_rejects_non_integer_slide_order(self):
        source = Presentation()
        for _ in range(10):
            source.slides.add_slide(source.slide_layouts[6])
        output = BytesIO()
        source.save(output)

        for invalid_order in (
            [1, 2, 3, 4, 5, 6, 7, 8, 9, "10"],
            [1, 2, 3, 4, 5, 6, 7, 8, 9, True],
        ):
            with self.subTest(order=invalid_order):
                with self.assertRaisesRegex(ValueError, "Tanlangan shablon slaydlari ro‘yxati noto‘g‘ri"):
                    build_presentation(
                        output.getvalue(), {}, 10, slide_order=invalid_order
                    )



    def test_layout_plan_is_authoritative_for_text_and_table_placements(self):
        template_bytes = self.make_template()
        info = inspect_template(template_bytes)
        title = next(shape for shape in info["slides"][0]["shapes"] if not shape.get("has_table"))
        table = next(shape for shape in info["slides"][0]["shapes"] if shape.get("has_table"))
        title_id, table_id = title["shape_id"], table["shape_id"]
        placements = [
            {"slide": 1, "shape_id": title_id, "text": "Ruxsat etilgan sarlavha"},
            {"slide": 1, "shape_id": table_id, "cell_row": 1, "cell_column": 1,
             "text": "Ruxsat berilmagan jadval"},
        ]
        text_only_plan = {"plans": [{
            "output_slide": 1, "source_template_slide": 1,
            "target_regions": {"text": [{"shape_id": title_id}], "tables": []},
        }]}
        clean = _sanitize_template_placements(placements, info, [1], text_only_plan)
        self.assertEqual(clean, {f"1:{title_id}": "Ruxsat etilgan sarlavha"})

        table_plan = {"plans": [{
            "output_slide": 1, "source_template_slide": 1,
            "target_regions": {"text": [{"shape_id": title_id}],
                               "tables": [{"shape_id": table_id}]},
        }]}
        clean_with_table = _sanitize_template_placements(placements, info, [1], table_plan)
        self.assertIn(f"1:{table_id}:1:1", clean_with_table)




    def test_inspection_detects_native_chart_shape_and_geometry(self):
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        data = CategoryChartData()
        data.categories = ["A", "B"]
        data.add_series("Qiymat", (10, 20))
        chart = slide.shapes.add_chart(
            XL_CHART_TYPE.COLUMN_CLUSTERED,
            Inches(1), Inches(1), Inches(8), Inches(4), data,
        )
        output = BytesIO()
        presentation.save(output)
        info = inspect_template(output.getvalue())
        element = next(item for item in info["slides"][0]["elements"] if item["shape_id"] == chart.shape_id)
        self.assertTrue(element["has_chart"])
        self.assertEqual(info["slides"][0]["layout"]["chart_regions"][0]["shape_id"], chart.shape_id)




    def test_builtin_theme_uses_fixed_order_universal_layout_plan_for_all_supported_counts(self):
        for count in range(10, 26):
            with self.subTest(slide_count=count):
                template_bytes = build_theme_template("academic", count)
                info = inspect_template(template_bytes)
                mapping = build_builtin_template_mapping(count, {"MAVZU": "Sinov mavzusi"}, info)
                expected = list(range(1, count + 1))
                self.assertEqual(mapping["slide_order"], expected)
                self.assertEqual(mapping["layout_plan"]["slide_count"], count)
                self.assertTrue(mapping["layout_plan"]["source_assignments_unique"])
                self.assertEqual(
                    [plan["source_template_slide"] for plan in mapping["layout_plan"]["plans"]],
                    expected,
                )
                self.assertEqual(mapping["layout_plan"]["plans"][0]["target_regions"]["visuals"], [])
                self.assertEqual(
                    len(mapping["layout_plan"]["plans"][3]["target_regions"]["visuals"]), 1
                )

    def test_build_presentation_rejects_layout_plan_order_mismatch(self):
        source = Presentation()
        for _ in range(10):
            source.slides.add_slide(source.slide_layouts[6])
        output = BytesIO()
        source.save(output)
        invalid_plan = {
            "plans": [
                {"output_slide": index, "source_template_slide": 10 - index + 1}
                for index in range(1, 11)
            ]
        }
        with self.assertRaisesRegex(ValueError, "rejasiga mos emas"):
            build_presentation(
                output.getvalue(), {}, 10,
                slide_order=list(range(1, 11)), layout_plan=invalid_plan,
            )




    def test_builtin_pptx_assembly_consumes_the_universal_layout_plan(self):
        count = 10
        template_bytes = build_theme_template("academic", count)
        info = inspect_template(template_bytes)
        replacements = {
            "MAVZU": "Universal Layout Engine sinovi",
            "ISM_FAMILYA": "Test muallifi",
            "GURUH": "105-guruh",
            "KIRISH_MATNI": "Kirish uchun sinov matni.",
            "XULOSA": "Xulosa uchun sinov matni.",
            "ADABIYOTLAR": "1. Rasmiy manba. 2. Ilmiy adabiyot. 3. O‘quv qo‘llanma.",
        }
        structure = get_slide_structure(count)
        for number in range(1, 6):
            replacements[f"REJA_{number}"] = f"Reja {number}" if number <= structure["plans_count"] else ""
            replacements[f"REJA_{number}_SARLAVHA"] = f"Reja {number} sarlavhasi"
            for part in range(1, structure["max_parts"] + 1):
                replacements[content_field(number, part)] = f"Reja {number}, qism {part} uchun mazmun."
        mapping = build_builtin_template_mapping(count, replacements, info)
        result = build_presentation(
            template_bytes, replacements, count,
            mapping["placements"], mapping["slide_order"],
            theme_code="academic", layout_plan=mapping["layout_plan"],
        )
        generated = Presentation(BytesIO(result))
        self.assertEqual(len(generated.slides), count)
        self.assertFalse(any("{{" in shape.text for slide in generated.slides for shape in slide.shapes if shape.has_text_frame))
        self.assertGreater(len(generated.slides[3].shapes), len(Presentation(BytesIO(template_bytes)).slides[3].shapes))




    def test_semantic_slide_sequence_extracts_only_same_unit_numeric_series(self):
        replacements = {
            "MAVZU": "Mavzu",
            "REJA_1_SARLAVHA": "Raqamli ko‘rsatkichlar",
            "REJA_1_MATN": "Aholi soni 25 mln. Hudud ko‘rsatkichi 40 mln.",
            "REJA_2_MATN": "Masofa 12 km va 18 km.",
            "REJA_3_MATN": "Foiz 20% va 30 kg aralash birlik.",
        }
        slides = build_semantic_slide_sequence(replacements, 10)
        self.assertEqual(slides[3]["intent"] if "intent" in slides[3] else "content", "content")
        self.assertEqual([item["value"] for item in slides[3]["values"]], [25.0, 40.0])
        self.assertEqual(_extract_grounded_chart_values("10 kg va 20 km"), [])
        self.assertEqual(_extract_grounded_chart_values("20% va 30 foiz")[1]["unit"], "foiz")



if __name__ == "__main__":
    unittest.main()
