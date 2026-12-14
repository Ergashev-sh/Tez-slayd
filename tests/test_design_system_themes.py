"""Regression coverage for the canonical eight-theme Gamma design system."""
from pathlib import Path

from design_system.themes import THEMES, get_theme
from src.export.pptx_native import _theme_palette
from src.templates.slide_renderer import render_deck_html


ROOT = Path(__file__).resolve().parents[1]
THEME_IDS = {
    "midnight_tech", "minimal_editorial", "corporate_royal", "emerald_growth",
    "warm_terracotta", "cyber_violet", "clean_slate", "sunset_pitch",
}


def _deck():
    slides = [
        {"role":"title","title":"Gamma dizayn tizimi","subtitle":"8 professional mavzu","layout_type":"hero_title"},
        {"role":"content","title":"Bento kartochkalar","layout_type":"bento_grid","cards":[
            {"icon":"lightbulb","heading":"G‘oya","body":"Yaxshi tuzilgan kontent."},
            {"icon":"chart","heading":"Tahlil","body":"Dalillarga asoslangan qaror."},
            {"icon":"users","heading":"Jamoa","body":"Birgalikda ishlash."}]},
        {"role":"content","title":"Statistika","gamma_layout_type":"big_stats","values":[
            {"value":87,"unit":"%","label":"Samaradorlik"},{"value":3.5,"unit":"x","label":"O‘sish"},{"value":2026,"label":"Yil"}]},
        {"role":"content","title":"Taqqoslash","comparison_sides":[
            {"title":"Oldin","body":"An’anaviy yondashuv"},{"title":"Keyin","body":"Modulli yondashuv"}]},
        {"role":"content","title":"Bosqichlar","steps":["Tahlil","Reja","Amal","Natija"]},
        {"role":"content","title":"Asosiy fikr","quote":"Dizayn mazmunni kuchaytiradi.","attribution":"Tez Slayd"},
        {"role":"content","title":"Rasm bilan matn","gamma_layout_type":"split_image_text","cards":[
            {"icon":"target","heading":"Maqsad","body":"Aniq va ixcham."}]},
        {"role":"content","title":"Kartochka 2","cards":[{"icon":"shield","heading":"Ishonch","body":"Xavfsiz yondashuv."}]},
        {"role":"conclusion","title":"Xulosa","body":"Bir xil tokenlar preview va PPTXda ishlaydi."},
        {"role":"thanks","title":"Rahmat"},
    ]
    return slides


def test_exactly_eight_canonical_themes_and_legacy_fallbacks():
    assert set(THEMES) == THEME_IDS
    assert get_theme("Editorial").id == "minimal_editorial"
    assert get_theme("Horizon").id == "warm_terracotta"
    assert get_theme("unknown-legacy-theme").id == "clean_slate"
    for theme_id in THEME_IDS:
        theme = get_theme(theme_id)
        assert theme.accent_soft.endswith("26")
        palette = _theme_palette(theme_id)
        assert palette["bg"] == theme.bg_canvas.lstrip("#")
        assert palette["card"] == theme.bg_card.lstrip("#")
        assert palette["accent"] == theme.accent_primary.lstrip("#")


def test_theme_css_declares_all_required_tokens():
    css = (ROOT / "New dizayn/src/static/css/themes.css").read_text(encoding="utf-8")
    for theme_id in THEME_IDS:
        assert f':root[data-theme="{theme_id}"]' in css
    for token in ("--bg-canvas","--bg-card","--bg-card-alt","--text-primary",
                  "--text-secondary","--accent-primary","--accent-soft",
                  "--border-color","--font-heading","--font-body","--radius-card"):
        assert token in css


def test_seven_gamma_layouts_render_as_visual_components_for_all_themes():
    for theme_id in THEME_IDS:
        html = render_deck_html(_deck(), theme=theme_id)
        assert f'data-theme="{theme_id}"' in html
        assert 'class="gamma-card-grid"' in html
        assert "<svg " in html
        assert 'class="gamma-stat-grid"' in html
        assert 'class="comparison-grid"' in html
        assert 'class="slide-quote"' in html
        assert "/miniapp/static/css/themes.css" in html
