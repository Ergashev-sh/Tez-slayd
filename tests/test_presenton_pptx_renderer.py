"""Tests for the Presenton template.json -> python-pptx layout renderer."""
import io
import json
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from src.export import presenton_layout_renderer as renderer
from src.export.pptx_native import SLIDE_H, SLIDE_W, build_editable_pptx


def _fixture_template() -> dict:
    """A small but schema-faithful Presenton template.json fixture.

    Mirrors the real shape described in YAKUNIY_TEXNIK_TOPSHIRIQ.md: a
    theme.colors / theme.fonts block, and layouts[] whose components[] mix
    a background vector card with title/subtitle/body/bullets text
    containers, each positioned on the 1280x720 design canvas.
    """
    return {
        "theme": {
            "colors": {
                "primary": "2563EB",
                "background": "0F172A",
                "card": "1E293B",
                "stroke": "334155",
                "primary_text": "FFFFFF",
                "background_text": "F8FAFC",
                "graph_0": "60A5FA",
                "graph_1": "34D399",
            },
            "fonts": {"primary": "Poppins", "body": "Inter"},
        },
        "layouts": [
            {
                "id": "title_slide",
                "description": "Cover slide with a centered title and subtitle",
                "components": [
                    {
                        "type": "vector",
                        "shape": "polygon",
                        "position": {"x": 0, "y": 0},
                        "points": [
                            {"x": 0, "y": 0}, {"x": 1280, "y": 0},
                            {"x": 1280, "y": 720}, {"x": 0, "y": 720},
                        ],
                        "fill": {"color": "0F172A", "opacity": 1},
                    },
                    {
                        "type": "vector",
                        "shape": "polygon",
                        "position": {"x": 0, "y": 0},
                        "points": [
                            {"x": 60, "y": 60}, {"x": 420, "y": 60}, {"x": 240, "y": 160},
                        ],
                        "fill": {"color": "2563EB", "opacity": 0.4},
                        "stroke": {"color": "334155", "width": 1},
                    },
                ],
                "elements": [
                    {
                        "type": "title",
                        "position": {"x": 120, "y": 280},
                        "size": {"width": 1040, "height": 140},
                        "style": {"align": "center", "font_size": 40},
                    },
                    {
                        "type": "subtitle",
                        "position": {"x": 160, "y": 440},
                        "size": {"width": 960, "height": 80},
                        "style": {"align": "center", "font_size": 18},
                    },
                ],
            },
            {
                "id": "bullet_points",
                "description": "Title with a left body paragraph and bullet list",
                "components": [
                    {
                        "type": "vector",
                        "shape": "polygon",
                        "position": {"x": 0, "y": 0},
                        "points": [
                            {"x": 0, "y": 0}, {"x": 1280, "y": 0},
                            {"x": 1280, "y": 720}, {"x": 0, "y": 720},
                        ],
                        "fill": {"color": "0F172A"},
                    },
                ],
                "elements": [
                    {
                        "type": "title",
                        "position": {"x": 80, "y": 60},
                        "size": {"width": 1120, "height": 90},
                    },
                    {
                        "type": "body",
                        "position": {"x": 80, "y": 170},
                        "size": {"width": 1120, "height": 110},
                    },
                    {
                        "type": "bullets",
                        "position": {"x": 100, "y": 300},
                        "size": {"width": 1080, "height": 380},
                    },
                ],
            },
            {
                "id": "comparison_layout",
                "description": "Two-column comparison layout",
                "components": [],
                "elements": [
                    {"type": "title", "position": {"x": 80, "y": 50}, "size": {"width": 1120, "height": 80}},
                    {"type": "bullets", "position": {"x": 80, "y": 160}, "size": {"width": 1080, "height": 500}},
                ],
            },
        ],
    }


def _write_template(root: Path, theme_id: str, template: dict, *, image_name: str | None = None) -> None:
    theme_dir = root / theme_id
    theme_dir.mkdir(parents=True, exist_ok=True)
    (theme_dir / "template.json").write_text(json.dumps(template), encoding="utf-8")
    if image_name:
        static_dir = theme_dir / "static"
        static_dir.mkdir(parents=True, exist_ok=True)
        # Smallest possible valid 1x1 PNG, just to exercise the image path.
        png_bytes = bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452000000010000000108020000009077"
            "53de0000000c4944415408d763f8cfc0c0c000000300010107269d6f000000"
            "0049454e44ae426082"
        )
        (static_dir / image_name).write_bytes(png_bytes)


def _make_slide_item(**overrides) -> dict:
    item = {
        "role": "content",
        "title": "Sinov sarlavhasi",
        "subtitle": "",
        "body": "",
        "bullets": ["Birinchi band", "Ikkinchi band", "Uchinchi band"],
        "selected_archetype": "single_focus",
        "layout_plan": {"selected_archetype": "single_focus"},
    }
    item.update(overrides)
    return item


class PresentonTemplateLoadingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(renderer.clear_cache)
        self.root = Path(self._tmp.name)
        self._original_root = renderer.TEMPLATES_ROOT
        renderer.TEMPLATES_ROOT = self.root
        self.addCleanup(self._restore_root)

    def _restore_root(self):
        renderer.TEMPLATES_ROOT = self._original_root

    def test_missing_template_returns_none(self):
        self.assertIsNone(renderer.load_template("no-such-theme"))

    def test_loads_and_caches_template(self):
        _write_template(self.root, "demo-theme", _fixture_template())
        template = renderer.load_template("demo-theme")
        self.assertIsInstance(template, dict)
        self.assertEqual(template["theme"]["colors"]["background"], "0F172A")
        # Second call hits the one-slot cache rather than re-reading the file.
        again = renderer.load_template("demo-theme")
        self.assertIs(template, again)

    def test_clear_cache_drops_the_cached_template(self):
        _write_template(self.root, "demo-theme", _fixture_template())
        renderer.load_template("demo-theme")
        renderer.clear_cache()
        self.assertIsNone(renderer._cache["template"])
        self.assertIsNone(renderer._cache["theme_id"])

    def test_malformed_template_raises_instead_of_silently_falling_back(self):
        theme_dir = self.root / "broken-theme"
        theme_dir.mkdir(parents=True)
        (theme_dir / "template.json").write_text(json.dumps({"no_layouts": True}), encoding="utf-8")
        with self.assertRaises(ValueError):
            renderer.load_template("broken-theme")


class SelectLayoutTests(unittest.TestCase):
    def setUp(self):
        self.template = _fixture_template()

    def test_selects_title_layout_for_title_archetype(self):
        layout = renderer.select_layout(self.template, "title")
        self.assertEqual(layout["id"], "title_slide")

    def test_selects_bullet_layout_for_single_focus_archetype(self):
        layout = renderer.select_layout(self.template, "single_focus")
        self.assertEqual(layout["id"], "bullet_points")

    def test_selects_comparison_layout_for_comparison_archetype(self):
        layout = renderer.select_layout(self.template, "comparison")
        self.assertEqual(layout["id"], "comparison_layout")

    def test_unknown_archetype_falls_back_to_a_generic_layout(self):
        layout = renderer.select_layout(self.template, "some_future_archetype")
        self.assertIn(layout["id"], {"bullet_points", "title_slide", "comparison_layout"})

    def test_empty_layouts_list_raises_layout_not_found(self):
        with self.assertRaises(renderer.LayoutNotFoundError):
            renderer.select_layout({"layouts": []}, "title")


class CoordinateConversionTests(unittest.TestCase):
    def test_canvas_corners_map_to_slide_corners(self):
        self.assertEqual(renderer._emu_x(0), 0)
        self.assertEqual(renderer._emu_y(0), 0)
        self.assertEqual(renderer._emu_x(renderer.CANVAS_W), renderer.SLIDE_W_EMU)
        self.assertEqual(renderer._emu_y(renderer.CANVAS_H), renderer.SLIDE_H_EMU)

    def test_slide_emu_constants_match_pptx_native(self):
        self.assertEqual(renderer.SLIDE_W_EMU, int(SLIDE_W))
        self.assertEqual(renderer.SLIDE_H_EMU, int(SLIDE_H))

    def test_box_is_clamped_to_the_canvas(self):
        x, y, w, h = renderer._get_box({
            "position": {"x": 1200, "y": 700},
            "size": {"width": 500, "height": 500},
        })
        self.assertLessEqual(x + w, renderer.CANVAS_W)
        self.assertLessEqual(y + h, renderer.CANVAS_H)


class RenderSlideTests(unittest.TestCase):
    def setUp(self):
        self.template = _fixture_template()
        self.presentation = Presentation()
        self.presentation.slide_width = SLIDE_W
        self.presentation.slide_height = SLIDE_H
        self.blank = self.presentation.slide_layouts[6]

    def _add_slide(self):
        return self.presentation.slides.add_slide(self.blank)

    def test_renders_title_slide_with_vector_background_and_centered_title(self):
        slide = self._add_slide()
        item = _make_slide_item(
            role="title", title="Tez Slayd demo", subtitle="Demo taqdimot",
            selected_archetype="title", layout_plan={"selected_archetype": "title"},
        )
        renderer.render_slide(slide, item, 1, 10, "demo-theme", self.template, "Tez Slayd demo")

        texts = [shape.text_frame.text for shape in slide.shapes if shape.has_text_frame]
        self.assertTrue(any("Tez Slayd demo" in text for text in texts))
        self.assertTrue(any("Demo taqdimot" in text for text in texts))

        vector_shapes = [
            shape for shape in slide.shapes
            if shape.shape_type == MSO_SHAPE_TYPE.FREEFORM
        ]
        self.assertGreaterEqual(len(vector_shapes), 2)
        self.assertEqual(
            str(slide.background.fill.fore_color.rgb), "0F172A",
        )

    def test_renders_bullet_layout_with_body_and_bullets(self):
        slide = self._add_slide()
        item = _make_slide_item(
            title="Mavzu", body="Qisqa tushuntirish matni.",
            bullets=["Band A", "Band B"],
        )
        renderer.render_slide(slide, item, 2, 10, "demo-theme", self.template, "Mavzu")
        full_text = " ".join(shape.text_frame.text for shape in slide.shapes if shape.has_text_frame)
        self.assertIn("Mavzu", full_text)
        self.assertIn("Qisqa tushuntirish matni.", full_text)
        self.assertIn("Band A", full_text)
        self.assertIn("Band B", full_text)

    def test_all_shapes_stay_within_slide_bounds(self):
        slide = self._add_slide()
        item = _make_slide_item(title="Chegara sinovi", bullets=["Band"] * 8)
        renderer.render_slide(slide, item, 3, 10, "demo-theme", self.template, "Chegara sinovi")
        for shape in slide.shapes:
            self.assertGreaterEqual(shape.left, 0)
            self.assertGreaterEqual(shape.top, 0)
            self.assertLessEqual(shape.left + shape.width, SLIDE_W)
            self.assertLessEqual(shape.top + shape.height, SLIDE_H)

    def test_missing_image_file_is_skipped_without_raising(self):
        slide = self._add_slide()
        template = _fixture_template()
        template["layouts"][1]["elements"].append(
            {"type": "image", "src": "static/missing.png", "position": {"x": 0, "y": 0}, "size": {"width": 100, "height": 100}}
        )
        item = _make_slide_item()
        renderer.render_slide(slide, item, 4, 10, "demo-theme", template, "Mavzu")
        pictures = [s for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE]
        self.assertEqual(pictures, [])

    def test_path_traversal_image_src_is_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            original_root = renderer.TEMPLATES_ROOT
            renderer.TEMPLATES_ROOT = root
            try:
                _write_template(root, "demo-theme", self.template, image_name="logo.png")
                outside_target = root.parent / "secret.png"
                outside_target.write_bytes(b"not-a-real-png")
                self.addCleanup(lambda: outside_target.unlink(missing_ok=True))
                component = {
                    "src": "../../secret.png",
                    "position": {"x": 0, "y": 0},
                    "size": {"width": 50, "height": 50},
                }
                result = renderer._render_image(self.presentation.slides.add_slide(self.blank), component, "demo-theme")
                self.assertIsNone(result)
            finally:
                renderer.TEMPLATES_ROOT = original_root

    def test_empty_layouts_raises_layout_not_found_before_drawing_anything(self):
        slide = self._add_slide()
        item = _make_slide_item()
        with self.assertRaises(renderer.LayoutNotFoundError):
            renderer.render_slide(slide, item, 5, 10, "demo-theme", {"layouts": []}, "Mavzu")
        self.assertEqual(len(slide.shapes), 0)


class PptxNativeFallbackIntegrationTests(unittest.TestCase):
    """End-to-end: build_editable_pptx must use the Presenton renderer when a
    template.json exists for the theme, and must fall back cleanly to the
    standard archetype renderer when it does not (every built-in theme,
    today, and an unknown/malformed template either way)."""

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(renderer.clear_cache)
        self.root = Path(self._tmp.name)
        self._original_root = renderer.TEMPLATES_ROOT
        renderer.TEMPLATES_ROOT = self.root
        self.addCleanup(self._restore_root)

    def _restore_root(self):
        renderer.TEMPLATES_ROOT = self._original_root

    def _ten_slides(self):
        slides = [
            {
                "role": "content", "title": f"Slayd {i}",
                "bullets": [f"{i}-band birinchi", f"{i}-band ikkinchi"],
                "selected_archetype": "single_focus",
                "layout_plan": {"selected_archetype": "single_focus"},
            }
            for i in range(1, 11)
        ]
        slides[0].update(role="title", title="Demo taqdimot", subtitle="Kirish",
                          selected_archetype="title", layout_plan={"selected_archetype": "title"})
        return slides

    def test_falls_back_to_pptx_native_when_no_template_exists_for_theme(self):
        pptx_bytes = build_editable_pptx(self._ten_slides(), "academic-blue", "Fallback sinovi")
        presentation = Presentation(io.BytesIO(pptx_bytes))
        self.assertEqual(len(presentation.slides), 10)
        with zipfile.ZipFile(io.BytesIO(pptx_bytes)) as archive:
            slide_xml = [n for n in archive.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
            self.assertEqual(len(slide_xml), 10)

    def test_uses_presenton_renderer_and_produces_a_valid_opening_pptx_when_template_exists(self):
        _write_template(self.root, "academic-blue", _fixture_template())
        slides = self._ten_slides()
        pptx_bytes, report = build_editable_pptx(
            slides, "academic-blue", "Presenton sinovi", return_quality_report=True,
        )
        self.assertTrue(pptx_bytes.startswith(b"PK"))
        with zipfile.ZipFile(io.BytesIO(pptx_bytes)) as archive:
            self.assertIsNone(archive.testzip())
            slide_xml = [n for n in archive.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
            self.assertEqual(len(slide_xml), 10)

        presentation = Presentation(io.BytesIO(pptx_bytes))
        self.assertEqual(len(presentation.slides), 10)
        first_slide_text = " ".join(
            shape.text_frame.text for shape in presentation.slides[0].shapes if shape.has_text_frame
        )
        self.assertIn("Demo taqdimot", first_slide_text)
        self.assertEqual(report["slides_checked"], 10)
        self.assertEqual(report["out_of_bounds_shapes"], 0)
        # The template cache is dropped once the deck is built.
        self.assertIsNone(renderer._cache["template"])

    def test_falls_back_cleanly_when_template_json_is_malformed(self):
        theme_dir = self.root / "academic-blue"
        theme_dir.mkdir(parents=True)
        (theme_dir / "template.json").write_text("{not valid json", encoding="utf-8")
        pptx_bytes = build_editable_pptx(self._ten_slides(), "academic-blue", "Buzuq shablon sinovi")
        presentation = Presentation(io.BytesIO(pptx_bytes))
        self.assertEqual(len(presentation.slides), 10)


if __name__ == "__main__":
    unittest.main()
