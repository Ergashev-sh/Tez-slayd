"""Regression tests for isolated New dizayn slide renderer CSS."""

import re
import unittest
from pathlib import Path

from src.templates.builtin import _THEMES, get_theme
from src.export.pptx_native import _theme_palette


ROOT = Path(__file__).resolve().parents[1]
CSS_PATH = ROOT / "New dizayn" / "src" / "static" / "css" / "slide-renderer.css"


class NewDizaynSlideRendererCssTests(unittest.TestCase):
    def test_print_geometry_is_sixteen_to_nine(self) -> None:
        css = CSS_PATH.read_text(encoding="utf-8")
        self.assertIn("@page", css)
        self.assertIn("size: 13.333333in 7.5in", css)
        self.assertIn("width: 13.333333in", css)
        self.assertIn("height: 7.5in", css)

    def test_all_current_templates_have_slide_styles(self) -> None:
        css = CSS_PATH.read_text(encoding="utf-8")
        themes_css = (ROOT / "New dizayn" / "src" / "static" / "css" / "slide-themes.css").read_text(encoding="utf-8")
        for theme in _THEMES:
            with self.subTest(theme=theme):
                self.assertIn(f".theme-{theme}", themes_css)
        self.assertIn('.slide[class*="theme-"]', css)

    def test_each_theme_css_custom_property_matches_catalog_tokens(self) -> None:
        themes_css = (ROOT / "New dizayn" / "src" / "static" / "css" / "slide-themes.css").read_text(encoding="utf-8")
        css_names = {
            "bg_canvas": "--bg-canvas",
            "bg_card": "--bg-card",
            "bg_card_alt": "--bg-card-alt",
            "text_primary": "--text-primary",
            "text_muted": "--text-muted",
            "accent": "--accent",
            "border": "--border",
            "radius": "--radius",
        }
        for theme_id in _THEMES:
            with self.subTest(theme=theme_id):
                match = re.search(
                    rf"\.theme-{re.escape(theme_id)}\s*\{{([^}}]+)\}}",
                    themes_css,
                    re.DOTALL,
                )
                self.assertIsNotNone(match, f"Missing CSS block for {theme_id}")
                block = match.group(1)
                tokens = get_theme(theme_id)
                for token_name, css_name in css_names.items():
                    declaration = re.search(
                        rf"{re.escape(css_name)}\s*:\s*([^;]+);",
                        block,
                    )
                    self.assertIsNotNone(declaration, f"{theme_id}: missing {css_name}")
                    actual = declaration.group(1).strip()
                    expected = tokens[token_name]
                    if token_name != "radius":
                        expected = "#" + expected
                    self.assertEqual(actual.upper(), expected.upper(), f"{theme_id}: {css_name}")

    def test_slide_renderer_consumes_theme_custom_properties(self) -> None:
        css = CSS_PATH.read_text(encoding="utf-8")
        for variable in (
            "--bg-canvas", "--bg-card", "--bg-card-alt", "--text-primary",
            "--text-muted", "--accent", "--border", "--radius",
        ):
            with self.subTest(variable=variable):
                self.assertIn(f"var({variable}", css)

    def test_miniapp_dark_mode_safe_area_and_template_preview_contract(self) -> None:
        root = ROOT / "New dizayn" / "src"
        mini_css = (root / "static" / "css" / "miniapp.css").read_text(encoding="utf-8")
        mini_js = (root / "static" / "js" / "slide-preview.js").read_text(encoding="utf-8")
        bridge_js = (root / "static" / "js" / "miniapp-bridge.js").read_text(encoding="utf-8")
        html = (root / "templates" / "preview.html").read_text(encoding="utf-8")
        for selector in (
            'html[data-theme="dark"] body',
            'html[data-theme="dark"] .app-shell',
            'html[data-theme="dark"] .app-main',
            "padding-bottom: max(120px",
            ".filter-pills::-webkit-scrollbar",
            "object-fit: cover",
            "#modalSlideCanvas iframe",
            ".editor-validation",
        ):
            with self.subTest(selector=selector):
                self.assertIn(selector, mini_css)
        self.assertNotIn('<div class="mini-slide-heading">', mini_js)
        self.assertIn('state.modalPreviewSlideCount = slides.length || 1', mini_js)
        self.assertIn('state.modalSlideIndex + 1) + " / " + state.modalPreviewSlideCount', mini_js)
        for element_id in (
            "editorSubtitleInput", "editorBulletsInput", "editorValidationMessage",
        ):
            with self.subTest(element_id=element_id):
                self.assertIn(f'id="{element_id}"', html)
                self.assertIn(element_id, bridge_js)
        self.assertIn('"-versiya', bridge_js)
        self.assertIn('["civic", "Civic"]', bridge_js)
        self.assertIn('["verdant", "Verdant"]', bridge_js)

    def test_template_preview_modal_uses_fluid_16_by_9_canvas_and_palette(self) -> None:
        root = ROOT / "New dizayn" / "src"
        mini_css = (root / "static" / "css" / "miniapp.css").read_text(encoding="utf-8")
        mini_js = (root / "static" / "js" / "slide-preview.js").read_text(encoding="utf-8")
        html = (root / "templates" / "preview.html").read_text(encoding="utf-8")
        routes = (ROOT / "miniapp_routes.py").read_text(encoding="utf-8")
        self.assertIn('item["colors"] = dict(metadata.get("colors") or {})', routes)
        self.assertIn('item["font_family"] = str(metadata.get("font_family") or "Inter")', routes)
        self.assertIn(".tpl-html-badge", mini_css)
        self.assertIn("#modalSlideCanvas.live-render-preview", mini_css)
        self.assertIn("aspect-ratio: 16 / 9", mini_css)
        self.assertIn("width: 100%", mini_css)
        self.assertIn('const baseWidth = 1280', mini_js)
        self.assertIn('const baseHeight = 720', mini_js)
        self.assertIn('slide.style.width = baseWidth + "px"', mini_js)
        self.assertIn('slide.style.transform = "scale(" + scale + ")"', mini_js)
        self.assertIn('slide.style.transformOrigin = "top left"', mini_js)
        for token in ("palette.background", "palette.card", "palette.primary",
                      "palette.primary_text", "palette.background_text"):
            with self.subTest(token=token):
                self.assertIn(token, mini_js)
        self.assertIn("clamp(20px,5vw,48px)", mini_js)
        self.assertIn("clamp(14px,2.5vw,24px)", mini_js)
        self.assertIn('aria-describedby="modalDesignDesc"', html)
        self.assertIn("template-preview-stage", html)

    def test_template_preview_uses_fixed_canvas_footer_clearance_and_theme_card_tokens(self) -> None:
        mini_css = (ROOT / "New dizayn" / "src" / "static" / "css" / "miniapp.css").read_text(encoding="utf-8")
        mini_js = (ROOT / "New dizayn" / "src" / "static" / "js" / "slide-preview.js").read_text(encoding="utf-8")
        self.assertIn("aspect-ratio: 16 / 9", mini_css)
        self.assertIn("overflow: hidden", mini_css)
        for token in (
            "--slide-card-bg", "--slide-primary", "--slide-stroke", "--slide-text",
            "padding-bottom:56px", ".slide .slide-top{display:none!important}",
            ".slide .slide-footer span:first-child{display:none!important}",
        ):
            with self.subTest(token=token):
                self.assertIn(token, mini_js)
        self.assertIn("border-left-color:var(--slide-primary)", mini_js)
        self.assertIn("position:absolute;right:58px;bottom:30px", mini_js)

    def test_styles_are_isolated_from_miniapp_shell(self) -> None:
        css = CSS_PATH.read_text(encoding="utf-8")
        self.assertNotIn(".app-shell", css)
        self.assertNotIn(".app-header", css)
        self.assertIn(".slide-footer", css)



    def test_archetype_preview_hooks_and_native_solid_token_fallbacks(self) -> None:
        css = CSS_PATH.read_text(encoding="utf-8")
        for archetype in ("single_focus", "two_column", "comparison", "process",
                          "timeline", "data_table", "chart", "visual_story",
                          "quote", "conclusion"):
            with self.subTest(archetype=archetype):
                self.assertIn(f'data-layout="{archetype}"', css)
        for theme_id in _THEMES:
            tokens = get_theme(theme_id)
            palette = _theme_palette(theme_id)
            self.assertEqual(palette["bg"], tokens["bg_canvas"])
            self.assertEqual(palette["card"], tokens["bg_card"])
            self.assertEqual(palette["card_alt"], tokens["bg_card_alt"])
            self.assertEqual(palette["text"], tokens["text_primary"])
            self.assertEqual(palette["muted"], tokens["text_muted"])
            self.assertEqual(palette["accent"], tokens["accent"])
            self.assertEqual(palette["border"], tokens["border"])

if __name__ == "__main__":
    unittest.main()
