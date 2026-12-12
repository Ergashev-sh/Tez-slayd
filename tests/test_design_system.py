import unittest
from pathlib import Path

from design_system import build_design_system
from design_system.themes import THEMES, get_theme, get_theme_rgb, hex_to_rgb


class DesignSystemTests(unittest.TestCase):
    def test_stage1_theme_catalog_contains_all_eight_profiles(self):
        expected = {
            "midnight_tech",
            "minimal_editorial",
            "corporate_royal",
            "emerald_growth",
            "warm_terracotta",
            "cyber_violet",
            "clean_slate",
            "sunset_pitch",
        }
        self.assertEqual(set(THEMES), expected)

    def test_stage1_theme_tokens_are_complete_and_valid_hex(self):
        required = {
            "bg_canvas", "bg_card", "bg_card_alt", "text_primary",
            "text_secondary", "accent_primary", "accent_soft",
            "border_color", "font_heading", "font_body", "border_radius",
        }
        for theme_id in THEMES:
            theme = get_theme(theme_id)
            self.assertEqual(set(theme), required)
            for name in required - {"font_heading", "font_body", "border_radius"}:
                self.assertRegex(theme[name], r"^#[0-9A-F]{6}(?:[0-9A-F]{2})?$")

    def test_stage1_theme_rgb_helpers_return_rgb_tuples(self):
        self.assertEqual(hex_to_rgb("#38BDF8"), (56, 189, 248))
        rgb_theme = get_theme_rgb("midnight_tech")
        self.assertEqual(rgb_theme["bg_canvas"], (11, 18, 32))
        self.assertEqual(rgb_theme["accent_primary"], (56, 189, 248))

    def test_stage1_css_contains_all_theme_selectors_and_token_aliases(self):
        css_path = Path("New dizayn/src/static/css/themes.css")
        css = css_path.read_text(encoding="utf-8")
        for theme_id in THEMES:
            self.assertIn(f':root[data-theme="{theme_id}"]', css)
        for token in (
            "bg_canvas", "bg_card", "bg_card_alt", "text_primary",
            "text_secondary", "accent_primary", "accent_soft",
            "border_color", "font_heading", "font_body", "border_radius",
        ):
            self.assertIn(f"--{token}", css)
    def make_template_info(self):
        return {
            "slides": [
                {
                    "slide": 1,
                    "layout": {
                        "roles": {"title": 1, "image": 1},
                        "text_regions": [{"shape_id": 1}],
                        "image_regions": [{"shape_id": 2}],
                        "visual_balance": {
                            "classification": "balanced", "overlap_count": 0,
                        },
                    },
                },
                {
                    "slide": 2,
                    "layout": {
                        "roles": {"table": 1},
                        "text_regions": [{"shape_id": 3}],
                        "image_regions": [],
                        "visual_balance": {
                            "classification": "dense", "overlap_count": 1,
                        },
                    },
                },
                {
                    "slide": 3,
                    "layout": {
                        "roles": {"content": 3},
                        "text_regions": [{"shape_id": 4}, {"shape_id": 5}, {"shape_id": 6}],
                        "image_regions": [],
                        "visual_balance": {
                            "classification": "balanced", "overlap_count": 0,
                        },
                    },
                },
            ]
        }

    def test_10_slide_sequence_has_fixed_conclusion_references_and_thanks(self):
        result = build_design_system(self.make_template_info(), 10)
        roles = [item["role"] for item in result["fixed_sequence"]]
        self.assertEqual(len(roles), 10)
        self.assertEqual(roles[-3:], ["conclusion", "references", "thanks"])
        self.assertEqual(roles[:3], ["title", "agenda", "introduction"])

    def test_15_slide_sequence_has_nine_content_slides(self):
        result = build_design_system(self.make_template_info(), 15)
        roles = [item["role"] for item in result["fixed_sequence"]]
        self.assertEqual(len(roles), 15)
        self.assertEqual(roles.count("content"), 9)
        self.assertEqual(roles[-3:], ["conclusion", "references", "thanks"])

    def test_20_slide_sequence_has_fourteen_content_slides(self):
        result = build_design_system(self.make_template_info(), 20)
        roles = [item["role"] for item in result["fixed_sequence"]]
        self.assertEqual(len(roles), 20)
        self.assertEqual(roles.count("content"), 14)
        self.assertEqual(roles[-3:], ["conclusion", "references", "thanks"])

    def test_source_layout_profiles_classify_tables_images_and_text_groups(self):
        result = build_design_system(self.make_template_info(), 10)
        profiles = result["source_layout_profiles"]
        self.assertEqual(profiles[0]["recommended_archetype"], "visual_story")
        self.assertEqual(profiles[1]["recommended_archetype"], "data_table")
        self.assertEqual(profiles[2]["recommended_archetype"], "two_column")

    def test_empty_template_profile_is_still_valid(self):
        result = build_design_system({"slides": []}, 10)
        self.assertEqual(result["source_layout_profiles"], [])
        self.assertEqual(len(result["fixed_sequence"]), 10)

    def test_every_slide_count_from_10_to_25_has_a_complete_sequence(self):
        for count in range(10, 26):
            with self.subTest(slide_count=count):
                result = build_design_system({"slides": []}, count)
                roles = [item["role"] for item in result["fixed_sequence"]]
                self.assertEqual(len(roles), count)
                self.assertEqual(roles[:3], ["title", "agenda", "introduction"])
                self.assertEqual(roles.count("content"), count - 6)
                self.assertEqual(roles[-3:], ["conclusion", "references", "thanks"])

    def test_slide_count_above_25_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "10 dan 25"):
            build_design_system({"slides": []}, 26)

    def test_design_profiles_never_claim_to_change_template_style(self):
        result = build_design_system(self.make_template_info(), 10)
        self.assertTrue(any("ranglari" in rule for rule in result["preservation_rules"]))
        self.assertEqual(result["version"], 1)

    def test_malformed_layout_metadata_degrades_to_safe_defaults(self):
        result = build_design_system({
            "slides": [
                {"slide": 1, "layout": None},
                {"slide": 2, "layout": "unexpected"},
                {"slide": 3, "layout": {"roles": "bad", "text_regions": 42,
                                         "image_regions": {}, "visual_balance": []}},
                None,
                "bad slide",
            ]
        }, 10)
        profiles = result["source_layout_profiles"]
        self.assertEqual(len(profiles), 3)
        self.assertTrue(all(p["recommended_archetype"] == "single_focus" for p in profiles))
        self.assertEqual(profiles[2]["table_count"], 0)
        self.assertEqual(profiles[2]["overlap_count"], 0)

    def test_malformed_slide_collection_is_treated_as_empty(self):
        for slides in (None, "not-a-list", {"slide": 1}):
            result = build_design_system({"slides": slides}, 10)
            self.assertEqual(result["source_layout_profiles"], [])

    def test_boolean_slide_count_is_not_accepted_as_integer(self):
        with self.assertRaises(ValueError):
            build_design_system({"slides": []}, True)


if __name__ == "__main__":
    unittest.main()
