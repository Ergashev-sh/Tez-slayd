import unittest
from unittest.mock import patch
from universal_layout_engine import build_layout_plan, _global_assignment


class UniversalLayoutEngineTests(unittest.TestCase):
    def template(self):
        return {"slide_width": 13.33, "slide_height": 7.5, "slides": [
            {"slide": 1, "elements": [
                {"shape_id": 1, "has_text": True, "has_table": False, "is_picture": False,
                 "role": "title", "x": 1, "y": .3, "width": 10, "height": .7, "word_capacity": 12},
                {"shape_id": 2, "has_text": True, "has_table": False, "is_picture": False,
                 "role": "main_content", "x": 1, "y": 1.5, "width": 6, "height": 4, "word_capacity": 65},
                {"shape_id": 3, "has_text": False, "has_table": False, "is_picture": True,
                 "x": 8, "y": 1.5, "width": 4, "height": 4},
            ], "layout": {"text_regions": [
                {"shape_id": 1, "role": "title", "word_capacity": 12, "x": 1, "y": .3, "width": 10, "height": .7},
                {"shape_id": 2, "role": "main_content", "word_capacity": 65, "x": 1, "y": 1.5, "width": 6, "height": 4}],
                "image_regions": [{"shape_id": 3, "x": 8, "y": 1.5, "width": 4, "height": 4}],
                "visual_balance": {"classification": "balanced", "overlap_count": 0},
                "occupied_area_ratio_estimate": .5}},
            {"slide": 2, "elements": [
                {"shape_id": 4, "has_text": False, "has_table": True, "x": 1, "y": 1,
                 "width": 10, "height": 4, "word_capacity": 50}
             ], "layout": {"roles": {"table": 1},
             "text_regions": [{"shape_id": 5, "role": "content", "word_capacity": 50, "x": 1, "y": 1, "width": 10, "height": 4}],
             "image_regions": [], "visual_balance": {"classification": "balanced", "overlap_count": 0}}}
        ]}

    def test_explicit_comparison_is_explainable_and_deterministic(self):
        slides = [{"role": "content", "intent": "comparison", "title": "A va B",
                   "comparison_sides": [{"title": "A"}, {"title": "B"}],
                   "body": "Ikki yondashuvni taqqoslash."}]
        first = build_layout_plan(slides, self.template())
        second = build_layout_plan(slides, self.template())
        self.assertEqual(first, second)
        self.assertEqual(first["plans"][0]["content_intent"], "comparison")
        self.assertTrue(first["plans"][0]["selection_reason"])

    def test_chart_requires_structured_values(self):
        plan = build_layout_plan([{"role": "content", "intent": "chart", "body": "Raqamlar haqida"}], self.template())
        self.assertEqual(plan["plans"][0]["selected_archetype"], "single_focus")
        self.assertIsNotNone(plan["plans"][0]["fallback"])

    def test_timeline_requires_grounded_events(self):
        plan = build_layout_plan([{"intent": "timeline", "body": "Tarixiy voqealar"}], self.template())
        self.assertEqual(plan["plans"][0]["selected_archetype"], "single_focus")

    def test_template_missing_uses_safe_renderer_fallback(self):
        plan = build_layout_plan([{"title": "Mavzu", "body": "Izoh"}], {})
        self.assertEqual(plan["plans"][0]["source_template_slide"], None)
        self.assertIn("standart", plan["plans"][0]["fallback"])

    def test_table_intent_selects_table_template_when_available(self):
        plan = build_layout_plan([{"intent": "data_table", "rows": [["Ustun", "Qiymat"], ["A", "B"]], "body": "Jadval"}], self.template())
        self.assertEqual(plan["plans"][0]["source_template_slide"], 2)
        self.assertEqual(plan["plans"][0]["selected_archetype"], "data_table")

    def test_all_10_to_25_slide_counts_have_one_plan_per_slide(self):
        for count in range(10, 26):
            plan = build_layout_plan([{"role": "content", "title": f"Slide {i}", "body": "Mazmun"} for i in range(count)], self.template())
            self.assertEqual(plan["slide_count"], count)
            self.assertEqual(len(plan["plans"]), count)
            self.assertEqual([p["output_slide"] for p in plan["plans"]], list(range(1, count + 1)))

    def test_untrusted_template_metadata_does_not_crash(self):
        plan = build_layout_plan([{"body": "Matn"}], {"slides": [None, "bad", {"layout": None}]})
        self.assertEqual(len(plan["plans"]), 1)
        self.assertEqual(plan["plans"][0]["selected_archetype"], "single_focus")


    def test_controlled_reuse_assigns_longer_decks_without_overusing_one_layout(self):
        slides = [{"role": "content", "intent": "single_focus", "body": "Matn " * 20}
                  for _ in range(5)]
        template = {"slide_width": 13.33, "slide_height": 7.5, "slides": [
            {"slide": i, "elements": [
                {"shape_id": i, "has_text": True, "role": "main_content",
                 "x": 1, "y": 1, "width": 10, "height": 5, "word_capacity": 60}
            ], "layout": {"text_regions": [
                {"shape_id": i, "role": "main_content", "x": 1, "y": 1,
                 "width": 10, "height": 5, "word_capacity": 60}
            ]}} for i in range(1, 4)
        ]}
        plan = build_layout_plan(slides, template)
        assigned = [p["source_template_slide"] for p in plan["plans"]
                    if p["source_template_slide"] is not None]
        counts = {source: assigned.count(source) for source in set(assigned)}
        self.assertEqual(len(assigned), 5)
        self.assertEqual(set(counts.values()), {1, 2})
        self.assertFalse(plan["source_assignments_unique"])
        self.assertEqual(plan["source_reuse_count"], 2)
        self.assertEqual(plan["unassigned_slide_count"], 0)

    def test_reuse_is_deterministic_and_invalid_candidates_still_fall_back(self):
        slides = [{"intent": "data_table", "rows": [["A", "B"], ["1", "2"]]}
                  for _ in range(4)]
        template = {"slide_width": 13.33, "slide_height": 7.5, "slides": [
            {"slide": 1, "elements": [], "layout": {"text_regions": [
                {"shape_id": 1, "role": "main_content", "x": 1, "y": 1,
                 "width": 10, "height": 5, "word_capacity": 60}
            ]}}
        ]}
        first = build_layout_plan(slides, template)
        second = build_layout_plan(slides, template)
        self.assertEqual(first, second)
        self.assertEqual(first["unassigned_slide_count"], 4)
        self.assertEqual(first["source_reuse_count"], 0)



    def test_out_of_bounds_regions_are_not_used(self):
        template = {"slide_width": 13.33, "slide_height": 7.5, "slides": [
            {"slide": 1, "elements": [], "layout": {"text_regions": [
                {"shape_id": 9, "role": "main_content", "word_capacity": 100,
                 "x": 12, "y": 1, "width": 5, "height": 4}
            ], "image_regions": []}}
        ]}
        plan = build_layout_plan([{"role": "content", "body": "Matn"}], template)
        self.assertEqual(plan["plans"][0]["target_regions"]["text"], [])
        self.assertEqual(plan["plans"][0]["content_metrics"]["invalid_region_count"], 1)
        self.assertEqual(plan["plans"][0]["selected_archetype"], "single_focus")




    def test_builtin_html_plan_uses_semantic_archetypes_without_template_geometry(self):
        slides = [
            {"role": "title", "title": "Mavzu"},
            {"role": "content", "intent": "comparison",
             "comparison_sides": [{"title": "A"}, {"title": "B"}]},
            {"role": "content", "intent": "chart", "values": [12, 18, 25]},
        ]
        plan = build_layout_plan(slides, {"renderer": "builtin_html"})
        self.assertEqual(
            [item["selected_archetype"] for item in plan["plans"]],
            ["title", "comparison", "chart"],
        )
        self.assertEqual(plan["unassigned_slide_count"], 3)
        self.assertTrue(plan["source_assignments_unique"])

    def test_chart_requires_numeric_values_and_native_chart_region(self):
        template = {"slide_width": 13.33, "slide_height": 7.5, "slides": [
            {"slide": 1, "elements": [
                {"shape_id": 8, "has_chart": True, "x": 1, "y": 1, "width": 8, "height": 4}
            ], "layout": {"text_regions": [
                {"shape_id": 9, "role": "main_content", "word_capacity": 30,
                 "x": 1, "y": 5.5, "width": 8, "height": 1}
            ]}}
        ]}
        plan = build_layout_plan(
            [{"intent": "chart", "values": [{"value": 10, "unit": "kg"}, {"value": 15, "unit": "kg"}]}],
            template,
        )
        self.assertEqual(plan["plans"][0]["selected_archetype"], "chart")
        self.assertEqual(len(plan["plans"][0]["target_regions"]["charts"]), 1)
        invalid = build_layout_plan(
            [{"intent": "chart", "values": [{"value": 10, "unit": "kg"}, {"value": 15, "unit": "m"}]}],
            template,
        )
        self.assertEqual(invalid["plans"][0]["selected_archetype"], "single_focus")

    def test_overlapping_text_region_is_excluded_from_safe_targets(self):
        template = {"slide_width": 13.33, "slide_height": 7.5, "slides": [
            {"slide": 1, "elements": [
                {"shape_id": 1, "has_text": True, "role": "main_content",
                 "x": 1, "y": 1, "width": 5, "height": 4},
                {"shape_id": 2, "is_picture": True,
                 "x": 2, "y": 2, "width": 4, "height": 3},
            ], "layout": {
                "text_regions": [{"shape_id": 1, "role": "main_content", "word_capacity": 50,
                                  "x": 1, "y": 1, "width": 5, "height": 4}],
                "image_regions": [{"shape_id": 2, "x": 2, "y": 2, "width": 4, "height": 3}],
                "overlaps": [{"first_shape_id": 1, "second_shape_id": 2}],
            }}
        ]}
        plan = build_layout_plan([{"role": "content", "body": "Matn"}], template)
        self.assertEqual(plan["plans"][0]["target_regions"]["text"], [])
        self.assertEqual(plan["plans"][0]["content_metrics"]["overlap_count"], 1)
        self.assertEqual(plan["plans"][0]["source_template_slide"], None)

    def test_footer_regions_are_never_used_for_content(self):
        template = {"slide_width": 13.33, "slide_height": 7.5, "slides": [
            {"slide": 1, "elements": [], "layout": {"text_regions": [
                {"shape_id": 1, "role": "footer", "word_capacity": 20,
                 "x": 1, "y": 7, "width": 10, "height": .3}
            ]}}
        ]}
        plan = build_layout_plan([{"role": "content", "body": "Matn"}], template)
        self.assertEqual(plan["plans"][0]["target_regions"]["text"], [])
        self.assertEqual(plan["plans"][0]["source_template_slide"], None)

    def test_text_capacity_overflow_is_reported(self):
        template = {"slide_width": 13.33, "slide_height": 7.5, "slides": [
            {"slide": 1, "elements": [], "layout": {"text_regions": [
                {"shape_id": 1, "role": "main_content", "word_capacity": 4,
                 "x": 1, "y": 1, "width": 5, "height": 2}
            ]}}
        ]}
        plan = build_layout_plan([{"role": "content", "body": "Bu matnda juda ko‘p so‘z mavjud"}], template)
        self.assertGreater(plan["plans"][0]["content_metrics"]["capacity_ratio"], 1.25)
        self.assertIn("sig‘imidan katta", plan["plans"][0]["fallback"])




    def test_hungarian_assignment_maximizes_total_deck_fit(self):
        assignment = _global_assignment([[0.90, 0.80], [0.85, 0.10]])
        self.assertEqual(assignment, [1, 0])

    def test_weak_template_candidates_are_left_unassigned(self):
        template = {"slide_width": 13.33, "slide_height": 7.5, "slides": [
            {"slide": 1, "elements": [], "layout": {"text_regions": []}}
        ]}
        plan = build_layout_plan([{"role": "content", "body": "Oddiy matn"}], template)
        self.assertIsNone(plan["plans"][0]["source_template_slide"])
        self.assertEqual(plan["unassigned_slide_count"], 1)
        self.assertIn("standart", plan["plans"][0]["fallback"])

    def test_table_rows_must_have_consistent_columns(self):
        plan = build_layout_plan([{
            "intent": "data_table", "rows": [["A", "B"], ["C", "D", "E"]],
        }], {"renderer": "builtin_html"})
        self.assertEqual(plan["plans"][0]["selected_archetype"], "single_focus")




    def test_malformed_region_arrays_are_ignored_safely(self):
        template = {"slide_width": 13.33, "slide_height": 7.5, "slides": [
            {"slide": 1, "elements": ["bad", None],
             "layout": {"text_regions": ["bad", None],
                        "image_regions": [False],
                        "visual_regions": ["not-a-region"],
                        "overlaps": ["malformed"]}}
        ]}
        plan = build_layout_plan([{"role": "content", "body": "Matn"}], template)
        self.assertEqual(plan["plans"][0]["target_regions"]["text"], [])
        self.assertIsNone(plan["plans"][0]["source_template_slide"])




    def test_repeat_policy_blocks_adjacent_variant_group_reuse(self):
        slides = [{"role": "concept", "intent": "single_focus", "body": f"Matn {i}"} for i in range(10)]
        plan = build_layout_plan(slides, {"renderer": "builtin_html"})
        selected = [item["selected_archetype"] for item in plan["plans"]]
        self.assertTrue(all(a != b for a, b in zip(selected, selected[1:])))
        self.assertTrue(all(item["repeat_policy"] for item in plan["plans"]))

    def test_repeat_policy_enforces_max_per_deck(self):
        slides = [{"role": "content", "intent": "title", "title": f"Muqova {i}"} for i in range(10)]
        plan = build_layout_plan(slides, {"renderer": "builtin_html"})
        selected = [item["selected_archetype"] for item in plan["plans"]]
        self.assertLessEqual(selected.count("title"), 1)
        self.assertTrue(any("repeat_policy" in str(item.get("fallback")) for item in plan["plans"][1:]))

    def test_ten_and_twenty_five_slide_decks_have_deterministic_policy_fallback(self):
        for count in (10, 25):
            slides = [{"role": "concept", "intent": "single_focus", "body": f"Matn {i}"} for i in range(count)]
            with patch("universal_layout_engine._catalog_repeat_policies", return_value={
                "title": {"max_per_deck": 1, "min_gap": 0, "variant_group": "only"}
            }):
                plan = build_layout_plan(slides, {"renderer": "builtin_html"})
            self.assertEqual(plan["slide_count"], count)
            self.assertTrue(all(item["selected_archetype"] == "single_focus" for item in plan["plans"]))
            self.assertTrue(all("deterministik single_focus" in str(item.get("fallback")) for item in plan["plans"]))

    def test_planner_rejects_unknown_explicit_layout_intent_via_safe_fallback(self):
        plan = build_layout_plan(
            [{"role": "concept", "intent": "not_a_catalog_layout", "body": "Oddiy matn"}],
            {"renderer": "builtin_html"},
        )
        self.assertEqual(plan["plans"][0]["selected_archetype"], "single_focus")
        self.assertIsNotNone(plan["plans"][0]["fallback"])


    def test_variant_group_gap_applies_across_different_archetypes(self):
        slides = [
            {"role": "content", "intent": "single_focus", "body": "Birinchi mazmun"},
            {"role": "content", "intent": "two_column", "comparison_sides": [{"title": "A"}, {"title": "B"}]},
        ]
        policies = {
            "single_focus": {"max_per_deck": None, "min_gap": 1, "variant_group": "shared-content"},
            "two_column": {"max_per_deck": None, "min_gap": 1, "variant_group": "shared-content"},
        }
        with patch("universal_layout_engine._catalog_repeat_policies", return_value=policies):
            plan = build_layout_plan(slides, {"renderer": "builtin_html"})
        self.assertEqual(plan["plans"][0]["selected_archetype"], "single_focus")
        self.assertEqual(plan["plans"][1]["selected_archetype"], "single_focus")
        self.assertIn("repeat_policy", str(plan["plans"][1]["fallback"]))

if __name__ == "__main__":
    unittest.main()
