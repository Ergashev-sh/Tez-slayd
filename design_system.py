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


def _archetype_for_layout(layout: dict) -> str:
    roles = layout.get("roles", {}) or {}
    text_count = len(layout.get("text_regions", []) or [])
    image_count = len(layout.get("image_regions", []) or [])
    table_count = int(roles.get("table", 0) or 0)
    density = (layout.get("visual_balance") or {}).get("classification")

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
    if slide_count not in (10, 15):
        raise ValueError("Faqat 10 yoki 15 slaydli dizayn tizimi qo‘llab-quvvatlanadi.")
    slides = template_info.get("slides", []) if isinstance(template_info, dict) else []
    slide_lookup = {
        item.get("slide"): item for item in slides
        if isinstance(item, dict) and isinstance(item.get("slide"), int)
    }
    sequence = SLIDE_ROLES_10 if slide_count == 10 else SLIDE_ROLES_15
    profiles = []
    for output_number, role in enumerate(sequence, 1):
        guidance = ARCHETYPE_GUIDANCE[role]
        if role in {"title", "agenda", "introduction", "conclusion", "references", "thanks"}:
            archetype = role
        else:
            # Candidate archetypes are summarized from source layouts by the
            # template mapper; no source slide is selected in this deterministic pass.
            archetype = "content"
        profiles.append({
            "output_slide": output_number,
            "role": role,
            "archetype": archetype,
            "guidance": guidance,
        })

    layouts = []
    for item in slides:
        if not isinstance(item, dict):
            continue
        layout = item.get("layout", {}) or {}
        visual = layout.get("visual_balance", {}) or {}
        layouts.append({
            "source_slide": item.get("slide"),
            "recommended_archetype": _archetype_for_layout(layout),
            "text_region_count": len(layout.get("text_regions", []) or []),
            "image_region_count": len(layout.get("image_regions", []) or []),
            "table_count": int((layout.get("roles", {}) or {}).get("table", 0) or 0),
            "visual_density": visual.get("classification", "unknown"),
            "overlap_count": int(visual.get("overlap_count", 0) or 0),
        })

    return {
        "version": 1,
        "slide_count": slide_count,
        "fixed_sequence": profiles,
        "source_layout_profiles": layouts,
        "preservation_rules": [
            "Mavjud shablon geometriyasi, ranglari, shriftlari, rasmlari va jadvallarini saqla.",
            "Faqat aniqlangan matn hududlari va jadval kataklarini to‘ldir.",
            "10/15 slaydning qat’iy ketma-ketligini saqla.",
            "Xulosa adabiyotlardan oldin, rahmat slaydi esa eng oxirida bo‘lsin.",
        ],
    }
