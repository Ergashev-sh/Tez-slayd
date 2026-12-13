"""Regression tests for clean native PPTX branding and comparison headings."""
from io import BytesIO

from pptx import Presentation
from pptx.util import Inches

from src.export.pptx_native import build_editable_pptx


def _sample_slides():
    slides = [
        {"role": "title", "title": "Quyosh energiyasi", "subtitle": "Qayta tiklanuvchi manbalar"},
        {"role": "agenda", "title": "Reja", "bullets": ["Quyosh", "Shamol", "Natijalar"]},
        {"role": "introduction", "title": "Kirish", "body": "Energiya manbalari haqida"},
        {
            "role": "content", "title": "Ikki manbani taqqoslash",
            "selected_archetype": "comparison",
            "comparison_sides": [
                {"title": "Quyosh panellari", "bullets": ["Quyosh nuri elektrga aylanadi"]},
                {"title": "Shamol turbinalari", "bullets": ["Havo oqimi elektr ishlab chiqaradi"]},
            ],
        },
    ]
    slides.extend(
        {"role": "content", "title": f"Tahlil {index}", "bullets": ["Asosiy dalil", "Amaliy natija"]}
        for index in range(5, 10)
    )
    slides.append({"role": "thanks", "title": "E’tiboringiz uchun rahmat"})
    return slides


def test_every_slide_has_only_one_lower_right_page_number_and_no_brand_repetition():
    pptx_bytes = build_editable_pptx(_sample_slides(), "academic-blue", "Quyosh energiyasi")
    presentation = Presentation(BytesIO(pptx_bytes))
    assert len(presentation.slides) == 10
    for index, slide in enumerate(presentation.slides, start=1):
        texts = [shape.text for shape in slide.shapes if getattr(shape, "has_text_frame", False)]
        assert not any("TEZ SLAYD" in value for value in texts)
        page_markers = [shape for shape in slide.shapes if getattr(shape, "has_text_frame", False)
                        and shape.text == f"{index:02d} / 10"]
        assert len(page_markers) == 1
        assert page_markers[0].top >= Inches(6.8)


def test_comparison_columns_keep_topic_specific_headings():
    pptx_bytes = build_editable_pptx(_sample_slides(), "academic-blue", "Quyosh energiyasi")
    presentation = Presentation(BytesIO(pptx_bytes))
    texts = [shape.text for shape in presentation.slides[3].shapes
             if getattr(shape, "has_text_frame", False)]
    assert "Quyosh panellari" in texts
    assert "Shamol turbinalari" in texts
    assert "1-qism" not in texts and "2-qism" not in texts
