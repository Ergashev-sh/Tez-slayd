"""Reusable semantic design profiles for template-aware slide generation.

The module is deliberately deterministic and dependency-free. It recommends
slide archetypes from existing template geometry; it never edits PPTX objects.
"""
from __future__ import annotations


SLIDE_ROLES_10 = [
    "title", "agenda", "introduction",
    "content", "content", "content", "content",
    "conclusion", "references", "thanks",
]
SLIDE_ROLES_15 = [
    "title", "agenda", "introduction",
    "content", "content", "content", "content", "content",
    "content", "content", "content", "content",
    "conclusion", "references", "thanks",
]
SLIDE_ROLES_20 = [
    "title", "agenda", "introduction",
    *("content" for _ in range(15)),
    "conclusion", "references", "thanks",
]

ARCHETYPE_GUIDANCE = {
    "title": "Mavzu va muallifga vizual urg‘u; matnni minimal saqla.",
    "agenda": "Reja bandlarini aniq ierarxiya yoki tartibli ro‘yxat bilan ko‘rsat.",
    "introduction": "Dolzarblik, maqsad va vazifani ixcham kirish blokida jamla.",
    "content": "Bitta asosiy fikrni aniq sarlavha va me’yoriy hajmdagi matn bilan yorit.",
    "single_focus": "Bitta asosiy g‘oya va qisqa izoh; ortiqcha bloklardan qoch.",
    "two_column": "Ikki teng mazmun guruhini yonma-yon taqqosla.",
    "comparison": "Faqat mavjud jadval yoki parallel matn hududlari bilan farqlarni ko‘rsat.",
    "process": "Bosqichlarni ketma-ket tartibda yorit; mavjud raqamli/label hududlaridan foydalan.",
    "visual_story": "Mavjud rasm hududini saqla, matnni unga mos qisqa izoh bilan chekla.",
    "data_table": "Mavjud jadvalni mazmunli ma’lumot bilan to‘ldir; yangi jadval yaratma.",
    "conclusion": "Natijalar va asosiy xulosalarni umumlashtir.",
    "references": "Manbalarni o‘qilishi oson, alohida qatorlarda joylashtir.",
    "thanks": "Faqat mavjud rahmat yozuvi; yangi mazmun qo‘shma.",
}


def _as_mapping(value) -> dict:
    """Treat malformed metadata as empty instead of crashing template analysis."""
    return value if isinstance(value, dict) else {}


def _as_list(value) -> list:
    return value if isinstance(value, list) else []


def _safe_nonnegative_int(value) -> int:
    if isinstance(value, bool):
        return 0
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError, OverflowError):
        return 0


def _archetype_for_layout(layout: dict) -> str:
    layout = _as_mapping(layout)
    roles = _as_mapping(layout.get("roles"))
    text_count = len(_as_list(layout.get("text_regions")))
    image_count = len(_as_list(layout.get("image_regions")))
    table_count = _safe_nonnegative_int(roles.get("table"))
    visual = _as_mapping(layout.get("visual_balance"))
    density = visual.get("classification")

    if table_count:
        return "data_table"
    if image_count and text_count:
        return "visual_story"
    if text_count >= 3:
        return "two_column" if text_count <= 4 else "comparison"
    if density == "dense":
        return "single_focus"
    return "process" if text_count == 2 else "single_focus"


def build_design_system(template_info: dict, slide_count: int) -> dict:
    """Build a compact semantic design brief from existing template layouts."""
    if isinstance(slide_count, bool) or slide_count not in (10, 15, 20):
        raise ValueError("Faqat 10, 15 yoki 20 slaydli dizayn tizimi qo‘llab-quvvatlanadi.")

    template_info = _as_mapping(template_info)
    slides = _as_list(template_info.get("slides"))
    sequence = {10: SLIDE_ROLES_10, 15: SLIDE_ROLES_15, 20: SLIDE_ROLES_20}[slide_count]
    profiles = []
    for output_number, role in enumerate(sequence, 1):
        profiles.append({
            "output_slide": output_number,
            "role": role,
            "archetype": role,
            "guidance": ARCHETYPE_GUIDANCE[role],
        })

    layouts = []
    for item in slides:
        if not isinstance(item, dict):
            continue
        layout = _as_mapping(item.get("layout"))
        roles = _as_mapping(layout.get("roles"))
        text_regions = _as_list(layout.get("text_regions"))
        image_regions = _as_list(layout.get("image_regions"))
        visual = _as_mapping(layout.get("visual_balance"))
        layouts.append({
            "source_slide": item.get("slide"),
            "recommended_archetype": _archetype_for_layout(layout),
            "text_region_count": len(text_regions),
            "image_region_count": len(image_regions),
            "table_count": _safe_nonnegative_int(roles.get("table")),
            "visual_density": visual.get("classification", "unknown"),
            "overlap_count": _safe_nonnegative_int(visual.get("overlap_count")),
        })

    return {
        "version": 1,
        "slide_count": slide_count,
        "fixed_sequence": profiles,
        "source_layout_profiles": layouts,
        "preservation_rules": [
            "Mavjud shablon geometriyasi, ranglari, shriftlari, rasmlari va jadvallarini saqla.",
            "Faqat aniqlangan matn hududlari va jadval kataklarini to‘ldir.",
            "10/15/20 slaydning qat’iy ketma-ketligini saqla.",
            "Xulosa adabiyotlardan oldin, rahmat slaydi esa eng oxirida bo‘lsin.",
        ],
    }
