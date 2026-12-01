"""Canonical slide-count rules shared by Tez Slayd generation components."""
from __future__ import annotations

MIN_SLIDES = 10
MAX_SLIDES = 25
FIXED_SLIDES = 6  # title, agenda, introduction, conclusion, references, thanks


def get_slide_structure(slide_count: int) -> dict:
    """Return a deterministic content-plan allocation for any supported deck size."""
    if (
        isinstance(slide_count, bool)
        or not isinstance(slide_count, int)
        or not MIN_SLIDES <= slide_count <= MAX_SLIDES
    ):
        raise ValueError(
            f"Slaydlar soni {MIN_SLIDES} dan {MAX_SLIDES} tagacha bo‘lishi kerak."
        )

    plans_count = 3 if slide_count <= 14 else 5
    body_slide_count = slide_count - FIXED_SLIDES

    # Keep the established 10-slide format unchanged: the third plan spans
    # the final two content slides.
    if slide_count == 10:
        plan_parts = (1, 1, 2)
    else:
        base, remainder = divmod(body_slide_count, plans_count)
        plan_parts = tuple(
            base + (1 if index < remainder else 0)
            for index in range(plans_count)
        )

    return {
        "slide_count": slide_count,
        "plans_count": plans_count,
        "body_slide_count": body_slide_count,
        "plan_parts": plan_parts,
        "max_parts": max(plan_parts),
    }


def content_field(plan_number: int, part_number: int) -> str:
    """Return the legacy-compatible JSON marker for one plan's content slide."""
    suffix = "" if part_number == 1 else f"_{part_number}"
    return f"REJA_{plan_number}_MATN{suffix}"


def iter_content_fields(slide_count: int):
    """Yield (plan_number, part_number, field_name) in presentation order."""
    structure = get_slide_structure(slide_count)
    for plan_number, part_count in enumerate(structure["plan_parts"], 1):
        for part_number in range(1, part_count + 1):
            yield plan_number, part_number, content_field(plan_number, part_number)
