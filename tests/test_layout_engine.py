import unittest

from layout_engine import analyze_slide_layout, classify_element


class LayoutEngineTests(unittest.TestCase):
    def test_classifies_title_and_main_content(self):
        title = {
            "shape_id": 1, "name": "Title", "has_text": True,
            "has_table": False, "is_picture": False,
            "x": 0.8, "y": 0.3, "width": 8.0, "height": 0.6,
            "text": "Taqdimot mavzusi",
        }
        body = {
            "shape_id": 2, "name": "Body", "has_text": True,
            "has_table": False, "is_picture": False,
            "x": 1.0, "y": 1.5, "width": 10.0, "height": 4.5,
            "text": "Asosiy mazmun",
        }
        self.assertEqual(classify_element(title, 13.33, 7.5), "title")
        self.assertEqual(classify_element(body, 13.33, 7.5), "main_content")

    def test_detects_images_tables_and_overlap(self):
        elements = [
            {"shape_id": 1, "name": "Body", "has_text": True, "has_table": False,
             "is_picture": False, "x": 1, "y": 1, "width": 5, "height": 3,
             "text": "Matn bloki"},
            {"shape_id": 2, "name": "Photo", "has_text": False, "has_table": False,
             "is_picture": True, "x": 4, "y": 2, "width": 4, "height": 3, "text": ""},
            {"shape_id": 3, "name": "Table", "has_text": False, "has_table": True,
             "is_picture": False, "x": 8, "y": 1, "width": 4, "height": 2, "text": ""},
        ]
        result = analyze_slide_layout(elements, 13.33, 7.5)
        self.assertEqual(result["roles"]["image"], 1)
        self.assertEqual(result["roles"]["table"], 1)
        self.assertEqual(len(result["overlaps"]), 1)
        self.assertEqual(result["overlaps"][0]["first_shape_id"], 1)

    def test_empty_slide_is_valid(self):
        result = analyze_slide_layout([], 13.33, 7.5)
        self.assertEqual(result["text_regions"], [])
        self.assertEqual(result["image_regions"], [])
        self.assertEqual(result["overlaps"], [])

    def test_visual_balance_classifies_sparse_and_dense_layouts(self):
        sparse = analyze_slide_layout([], 13.33, 7.5)
        self.assertEqual(sparse["visual_balance"]["classification"], "sparse")
        self.assertEqual(sparse["visual_balance"]["image_region_count"], 0)

        dense = analyze_slide_layout([
            {"shape_id": 1, "name": "Body", "has_text": True,
             "has_table": False, "is_picture": False,
             "x": 0, "y": 0, "width": 12, "height": 7,
             "text": "Asosiy mazmun"},
        ], 13.33, 7.5)
        self.assertEqual(dense["visual_balance"]["classification"], "dense")
        self.assertIn("ixcham", dense["visual_balance"]["advice"])

    def test_visual_balance_reports_image_and_overlap_counts(self):
        result = analyze_slide_layout([
            {"shape_id": 1, "name": "Body", "has_text": True,
             "has_table": False, "is_picture": False,
             "x": 1, "y": 1, "width": 6, "height": 4,
             "text": "Matn bloki"},
            {"shape_id": 2, "name": "Photo", "has_text": False,
             "has_table": False, "is_picture": True,
             "x": 4, "y": 2, "width": 4, "height": 3, "text": ""},
        ], 13.33, 7.5)
        self.assertEqual(result["visual_balance"]["image_region_count"], 1)
        self.assertEqual(result["visual_balance"]["overlap_count"], 1)



    def test_detects_native_chart_region_and_keeps_it_out_of_text_regions(self):
        chart = {
            "shape_id": 7, "name": "Chart 1", "has_chart": True,
            "has_text": False, "has_table": False, "is_picture": False,
            "x": 1, "y": 1, "width": 8, "height": 4, "text": "",
        }
        result = analyze_slide_layout([chart], 13.33, 7.5)
        self.assertEqual(result["roles"]["chart"], 1)
        self.assertEqual(result["chart_regions"][0]["shape_id"], 7)
        self.assertEqual(result["text_regions"], [])



if __name__ == "__main__":
    unittest.main()
