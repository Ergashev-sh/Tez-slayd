import io
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER

from src.templates.pptx_themes import build_theme_template
from pptx_validator import validate_pptx_bytes
from visual_engine import (
    apply_visual_assets,
    build_visual_prompt,
    normalize_generated_image,
    select_visual_targets,
    _cache_key,
    _read_cached_image,
    _write_cached_image,
    _write_cached_attribution,
    _read_cached_attribution,
    _is_visually_empty,
    _is_near_duplicate,
    _visual_fingerprint,
    VisualAssetCollection,
    select_empty_picture_placeholder_targets,
)


def make_png(width=800, height=600):
    output = io.BytesIO()
    Image.new("RGB", (width, height), "navy").save(output, format="PNG")
    return output.getvalue()


def make_plan():
    return {
        "renderer": "builtin_pptx",
        "plans": [
            {"output_slide": 1, "semantic_role": "title", "selected_archetype": "title",
             "target_regions": {"visuals": [{"kind": "reserved_visual_panel", "x": 7.25, "y": 1.85, "width": 5.25, "height": 4.65}]}},
            {"output_slide": 4, "semantic_role": "content", "selected_archetype": "single_focus",
             "target_regions": {"visuals": [{"kind": "reserved_visual_panel", "x": 7.25, "y": 1.85, "width": 5.25, "height": 4.65}]}},
            {"output_slide": 5, "semantic_role": "content", "selected_archetype": "visual_story",
             "target_regions": {"visuals": [{"kind": "reserved_visual_panel", "x": 7.25, "y": 1.85, "width": 5.25, "height": 4.65}]}},
            {"output_slide": 6, "semantic_role": "content", "selected_archetype": "process",
             "target_regions": {"visuals": [{"kind": "reserved_visual_panel", "x": 7.25, "y": 1.85, "width": 5.25, "height": 4.65}]}},
            {"output_slide": 7, "semantic_role": "content", "selected_archetype": "single_focus",
             "target_regions": {"visuals": [{"kind": "reserved_visual_panel", "x": 7.25, "y": 1.85, "width": 5.25, "height": 4.65}]}},
        ]
    }


class VisualEngineTests(unittest.TestCase):
    def test_visual_targets_are_content_only_and_budgeted(self):
        targets = select_visual_targets(make_plan(), max_images=2)
        self.assertEqual([item["output_slide"] for item in targets], [5, 6])

    def test_uploaded_template_cannot_opt_into_builtin_visual_panel(self):
        untrusted_uploaded_plan = {
            "plans": [{
                "output_slide": 4, "semantic_role": "content",
                "target_regions": {"visuals": [{
                    "kind": "reserved_visual_panel", "x": 7.25, "y": 1.85,
                    "width": 5.25, "height": 4.65,
                }]},
            }]
        }
        self.assertEqual(select_visual_targets(untrusted_uploaded_plan), [])
        template = build_theme_template("academic", 10)
        self.assertEqual(
            apply_visual_assets(template, {4: make_png()}, untrusted_uploaded_plan),
            template,
        )

    def test_visual_targets_require_explicit_reserved_panel(self):
        plan = {"plans": [{
            "output_slide": 4, "semantic_role": "content",
            "target_regions": {"visuals": [{"kind": "generic", "x": 1, "y": 1, "width": 2, "height": 2}]},
        }]}
        self.assertEqual(select_visual_targets(plan), [])

    def test_visual_prompt_is_grounded_and_forbids_rendered_text(self):
        prompt = build_visual_prompt("Sun’iy intellekt", "Neyron tarmoqlar", "Model ma’lumotlarni o‘rganadi.")
        self.assertIn("Sun’iy intellekt", prompt)
        self.assertIn("Neyron tarmoqlar", prompt)
        self.assertIn("No words", prompt)

    def test_normalize_generated_image_crops_to_panel_ratio(self):
        normalized = normalize_generated_image(make_png(1200, 600), aspect_ratio=1.1)
        with Image.open(io.BytesIO(normalized)) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertAlmostEqual(image.width / image.height, 1.1, delta=0.01)
            self.assertLessEqual(max(image.size), 1600)

    def test_normalize_rejects_invalid_or_oversized_data(self):
        with self.assertRaises(ValueError):
            normalize_generated_image(b"not an image")
        with self.assertRaises(ValueError):
            normalize_generated_image(b"x" * (12 * 1024 * 1024 + 1))

    def test_apply_visual_assets_only_uses_reserved_panel(self):
        template = build_theme_template("academic", 10)
        plan = {"renderer": "builtin_pptx", "plans": [
            {"output_slide": 1, "semantic_role": "title", "target_regions": {"visuals": []}},
            {"output_slide": 4, "semantic_role": "content",
             "target_regions": {"visuals": [{"kind": "reserved_visual_panel", "x": 7.25, "y": 1.85, "width": 5.25, "height": 4.65}]}},
        ]}
        output = apply_visual_assets(template, {1: make_png(), 4: make_png()}, plan)
        result = Presentation(io.BytesIO(output))
        self.assertEqual(len(result.slides), 10)
        self.assertFalse(any(shape.shape_type == 13 for shape in result.slides[0].shapes))
        self.assertTrue(any(shape.shape_type == 13 for shape in result.slides[3].shapes))

    def test_apply_visual_assets_noop_for_uploaded_template_regions(self):
        template = build_theme_template("academic", 10)
        plan = {"plans": [{
            "output_slide": 4, "semantic_role": "content",
            "target_regions": {"images": [{"x": 1, "y": 1, "width": 3, "height": 2}], "visuals": []},
        }]}
        self.assertEqual(apply_visual_assets(template, {4: make_png()}, plan), template)

    def _make_picture_placeholder_pptx(self):
        presentation = Presentation()
        picture_layout = next((
            layout for layout in presentation.slide_layouts
            if any(
                shape.is_placeholder
                and shape.placeholder_format.type == PP_PLACEHOLDER.PICTURE
                for shape in layout.placeholders
            )
        ), None)
        if picture_layout is None:
            self.skipTest("Default PowerPoint theme has no picture-placeholder layout.")
        presentation.slides.add_slide(picture_layout)
        output = io.BytesIO()
        presentation.save(output)
        return output.getvalue()

    def test_uploaded_template_targets_only_explicit_empty_picture_placeholder(self):
        template = self._make_picture_placeholder_pptx()
        targets = select_empty_picture_placeholder_targets(
            template, [1], max_images=2,
            layout_plan={"renderer": "uploaded_pptx", "plans": [{
                "output_slide": 1, "semantic_role": "content",
                "selected_archetype": "visual_story",
            }]},
        )
        self.assertEqual(len(targets), 1)
        self.assertEqual(targets[0]["output_slide"], 1)
        self.assertTrue(targets[0]["placeholder"])
        self.assertGreater(targets[0]["region"]["width"], 0)

    def test_uploaded_picture_placeholder_is_filled_without_overlaying_other_shapes(self):
        template = self._make_picture_placeholder_pptx()
        before = Presentation(io.BytesIO(template))
        original_count = len(before.slides[0].shapes)
        output = apply_visual_assets(template, {1: make_png(900, 600)}, {"renderer": "uploaded_pptx", "plans": [{
            "output_slide": 1, "semantic_role": "content", "target_regions": {"visuals": []},
        }]})
        after = Presentation(io.BytesIO(output))
        self.assertEqual(len(after.slides), 1)
        self.assertEqual(len(after.slides[0].shapes), original_count)
        inserted_placeholder = False
        for shape in after.slides[0].shapes:
            if not (shape.is_placeholder and shape.placeholder_format.type == PP_PLACEHOLDER.PICTURE):
                continue
            try:
                inserted_placeholder = bool(shape.image.blob)
            except (AttributeError, ValueError):
                inserted_placeholder = False
            if inserted_placeholder:
                break
        self.assertTrue(inserted_placeholder)
        self.assertTrue(validate_pptx_bytes(output, expected_slide_count=1))

    def test_uploaded_template_skips_title_picture_placeholders(self):
        presentation = Presentation()
        picture_layout = next((
            layout for layout in presentation.slide_layouts
            if any(
                shape.is_placeholder
                and shape.placeholder_format.type == PP_PLACEHOLDER.PICTURE
                for shape in layout.placeholders
            )
        ), None)
        if picture_layout is None:
            self.skipTest("Default PowerPoint theme has no picture-placeholder layout.")
        presentation.slides.add_slide(picture_layout)
        presentation.slides.add_slide(picture_layout)
        output = io.BytesIO()
        presentation.save(output)
        targets = select_empty_picture_placeholder_targets(
            output.getvalue(), [1, 2], max_images=2,
            layout_plan={"plans": [
                {"output_slide": 1, "semantic_role": "title"},
                {"output_slide": 2, "semantic_role": "content", "selected_archetype": "visual_story"},
            ]},
        )
        self.assertEqual([target["output_slide"] for target in targets], [2])

    def test_uploaded_template_does_not_replace_existing_picture(self):
        template = self._make_picture_placeholder_pptx()
        plan = {"renderer": "uploaded_pptx", "plans": [{
            "output_slide": 1, "semantic_role": "content", "target_regions": {"visuals": []},
        }]}
        filled = apply_visual_assets(template, {1: make_png()}, plan)
        self.assertEqual(select_empty_picture_placeholder_targets(filled, [1], 1, plan), [])
        unchanged = apply_visual_assets(filled, {1: make_png(900, 600)}, plan)
        self.assertEqual(unchanged, filled)

    def test_pexels_fallback_retains_credit_in_pptx_speaker_notes(self):
        from licensed_image_provider import LicensedImage
        from visual_engine import generate_visual_assets
        template = self._make_picture_placeholder_pptx()
        plan = {"renderer": "uploaded_pptx", "plans": [{
            "output_slide": 1, "semantic_role": "content",
            "selected_archetype": "visual_story",
        }]}
        image_stream = io.BytesIO()
        Image.effect_noise((900, 600), 80).convert("RGB").save(image_stream, format="PNG")
        licensed = LicensedImage(
            image_bytes=image_stream.getvalue(),
            photographer="Example Photographer",
            photographer_url="https://www.pexels.com/@example",
            source_url="https://www.pexels.com/photo/example-123/",
        )
        with tempfile.TemporaryDirectory() as cache_dir:
            with patch("licensed_image_provider.configured_pexels_image", return_value=licensed):
                assets = generate_visual_assets(
                    "", "Biologiya", plan, [{"title": "Hujayra", "body": "Tiriklik birligi"}],
                    max_images=1, image_generator=lambda **kwargs: None,
                    cache_dir=cache_dir, template_bytes=template, slide_order=[1],
                )
        self.assertEqual(list(assets), [1])
        self.assertEqual(assets.attributions[1]["photographer"], "Example Photographer")
        output = apply_visual_assets(template, assets, plan)
        result = Presentation(io.BytesIO(output))
        self.assertIn("Pexels", result.slides[0].notes_slide.notes_text_frame.text)
        self.assertIn("Example Photographer", result.slides[0].notes_slide.notes_text_frame.text)

    def test_uploaded_template_generation_uses_only_picture_placeholder(self):
        from visual_engine import generate_visual_assets
        template = self._make_picture_placeholder_pptx()
        calls = []

        def fake_generator(**kwargs):
            calls.append(kwargs)
            image_stream = io.BytesIO()
            Image.effect_noise((900, 600), 80).convert("RGB").save(image_stream, format="PNG")
            return image_stream.getvalue()

        with tempfile.TemporaryDirectory() as cache_dir:
            assets = generate_visual_assets(
                "", "Ekologiya", {"plans": [{
                    "output_slide": 1, "semantic_role": "content",
                    "selected_archetype": "visual_story", "target_regions": {"visuals": []},
                }]},
                [{"title": "Ekotizim", "body": "Tabiat muvozanati"}],
                max_images=1, image_generator=fake_generator, cache_dir=cache_dir,
                template_bytes=template, slide_order=[1],
            )
        self.assertEqual(list(assets), [1])
        self.assertEqual(len(calls), 1)
        uploaded_plan = {"renderer": "uploaded_pptx", "plans": [{
            "output_slide": 1, "semantic_role": "content",
        }]}
        completed = apply_visual_assets(template, assets, uploaded_plan)
        self.assertTrue(validate_pptx_bytes(completed, expected_slide_count=1))

    def test_apply_visual_assets_skips_out_of_bounds_regions(self):
        template = build_theme_template("academic", 10)
        plan = {"renderer": "builtin_pptx", "plans": [{
            "output_slide": 4, "semantic_role": "content",
            "target_regions": {"visuals": [{
                "kind": "reserved_visual_panel", "x": 11.8, "y": 6.2,
                "width": 2.0, "height": 1.0,
            }]},
        }]}
        self.assertEqual(apply_visual_assets(template, {4: make_png()}, plan), template)

    def test_generation_without_api_key_is_a_safe_noop(self):
        from visual_engine import generate_visual_assets
        self.assertEqual(generate_visual_assets("", "Mavzu", make_plan(), []), {})

    def test_visual_cache_round_trip_and_prompt_key_isolation(self):
        with tempfile.TemporaryDirectory() as cache_dir:
            prompt_key = _cache_key("prompt A", "model-x", 1.1)
            other_key = _cache_key("prompt B", "model-x", 1.1)
            self.assertNotEqual(prompt_key, other_key)
            image_bytes = normalize_generated_image(make_png(), 1.1)
            _write_cached_image(cache_dir, prompt_key, image_bytes)
            cached = _read_cached_image(cache_dir, prompt_key, 3600, 1.1)
            self.assertIsNotNone(cached)
            with Image.open(io.BytesIO(cached)) as image:
                self.assertAlmostEqual(image.width / image.height, 1.1, delta=0.01)
            self.assertIsNone(_read_cached_image(cache_dir, other_key, 3600, 1.1))

    def test_visual_cache_replacement_clears_stale_provider_credit(self):
        with tempfile.TemporaryDirectory() as cache_dir:
            key = _cache_key("same prompt", "model-x", 1.1)
            _write_cached_attribution(cache_dir, key, {"provider": "Pexels", "photographer": "Old"})
            self.assertIsNotNone(_read_cached_attribution(cache_dir, key))
            _write_cached_image(cache_dir, key, normalize_generated_image(make_png(), 1.1))
            self.assertIsNone(_read_cached_attribution(cache_dir, key))

    def test_visual_cache_expired_entry_is_removed(self):
        import os
        with tempfile.TemporaryDirectory() as cache_dir:
            key = _cache_key("old prompt", "model-x", 1.1)
            _write_cached_image(cache_dir, key, normalize_generated_image(make_png(), 1.1))
            path = os.path.join(cache_dir, key + ".jpg")
            os.utime(path, (1, 1))
            self.assertIsNone(_read_cached_image(cache_dir, key, 60, 1.1))
            self.assertFalse(os.path.exists(path))

    def test_visual_quality_checks_reject_blank_and_identical_images(self):
        blank = io.BytesIO()
        Image.new("RGB", (320, 240), "white").save(blank, format="PNG")
        blank_bytes = blank.getvalue()
        self.assertTrue(_is_visually_empty(blank_bytes))

        detailed_stream = io.BytesIO()
        Image.effect_noise((800, 600), 80).convert("RGB").save(detailed_stream, format="PNG")
        detailed = detailed_stream.getvalue()
        self.assertFalse(_is_visually_empty(detailed))
        fingerprint = _visual_fingerprint(detailed)
        self.assertTrue(_is_near_duplicate(detailed, [fingerprint]))
        self.assertFalse(_is_near_duplicate(detailed, []))

    def test_mocked_visual_provider_builds_valid_pptx_end_to_end(self):
        from visual_engine import generate_visual_assets
        calls = []

        def fake_generator(**kwargs):
            calls.append(kwargs)
            image_stream = io.BytesIO()
            Image.effect_noise((900, 600), 80).convert("RGB").save(image_stream, format="PNG")
            return image_stream.getvalue()

        semantic = [
            {"title": f"Slayd {index}", "body": "Mavzuga oid tushuntirish"}
            for index in range(1, 8)
        ]
        with tempfile.TemporaryDirectory() as cache_dir:
            assets = generate_visual_assets(
                "", "Raqamli texnologiyalar", make_plan(), semantic,
                max_images=1, image_generator=fake_generator, cache_dir=cache_dir,
            )
        template = build_theme_template("academic", 10)
        result_bytes = apply_visual_assets(template, assets, make_plan())
        result = Presentation(io.BytesIO(result_bytes))
        self.assertEqual(len(result.slides), 10)
        self.assertTrue(any(shape.shape_type == 13 for shape in result.slides[4].shapes))
        self.assertEqual(len(calls), 1)

    def test_mock_provider_failure_keeps_vector_fallback(self):
        from visual_engine import generate_visual_assets

        def failing_generator(**kwargs):
            raise RuntimeError("mock provider unavailable")

        semantic = [
            {"title": f"Slayd {index}", "body": "Mavzuga oid tushuntirish"}
            for index in range(1, 8)
        ]
        with tempfile.TemporaryDirectory() as cache_dir:
            assets = generate_visual_assets(
                "", "Raqamli texnologiyalar", make_plan(), semantic,
                max_images=1, image_generator=failing_generator, cache_dir=cache_dir,
            )
        self.assertEqual(assets, {})

    def test_mocked_visual_provider_generates_then_uses_cache(self):
        from visual_engine import generate_visual_assets
        calls = []

        def fake_generator(**kwargs):
            calls.append(kwargs)
            image_stream = io.BytesIO()
            Image.effect_noise((900, 600), 80).convert("RGB").save(image_stream, format="PNG")
            return image_stream.getvalue()

        semantic = [
            {"title": f"Slayd {index}", "body": "Mavzuga oid tushuntirish"}
            for index in range(1, 8)
        ]
        with tempfile.TemporaryDirectory() as cache_dir:
            first = generate_visual_assets(
                "", "Sun’iy intellekt", make_plan(), semantic,
                max_images=1, image_generator=fake_generator, cache_dir=cache_dir,
            )
            second = generate_visual_assets(
                "", "Sun’iy intellekt", make_plan(), semantic,
                max_images=1, image_generator=fake_generator, cache_dir=cache_dir,
            )
        self.assertEqual(list(first), [5])
        self.assertEqual(list(second), [5])
        self.assertEqual(len(calls), 1)
        self.assertIn("Sun’iy intellekt", calls[0]["prompt"])


if __name__ == "__main__":
    unittest.main()
