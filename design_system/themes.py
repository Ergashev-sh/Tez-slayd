"""Theme tokens for the Gamma-level presentation design system."""
from __future__ import annotations

import re
from typing import Final


THEMES: Final[dict[str, dict[str, str]]] = {
    "midnight_tech": {
        "bg_canvas": "#0B1220",
        "bg_card": "#111C2E",
        "bg_card_alt": "#172338",
        "text_primary": "#F8FAFC",
        "text_secondary": "#A7B5C8",
        "accent_primary": "#38BDF8",
        "accent_soft": "#38BDF826",
        "border_color": "#26364D",
        "font_heading": "Montserrat",
        "font_body": "Inter",
        "border_radius": "16px",
    },
    "minimal_editorial": {
        "bg_canvas": "#F7F5EF",
        "bg_card": "#FFFFFF",
        "bg_card_alt": "#ECE8DE",
        "text_primary": "#171717",
        "text_secondary": "#5F5F5F",
        "accent_primary": "#1F2937",
        "accent_soft": "#1F293726",
        "border_color": "#D8D4CA",
        "font_heading": "Montserrat",
        "font_body": "Inter",
        "border_radius": "12px",
    },
    "corporate_royal": {
        "bg_canvas": "#102A43",
        "bg_card": "#173F63",
        "bg_card_alt": "#1F4E79",
        "text_primary": "#FFFFFF",
        "text_secondary": "#C8D8E8",
        "accent_primary": "#D6B36A",
        "accent_soft": "#D6B36A26",
        "border_color": "#365D7A",
        "font_heading": "Montserrat",
        "font_body": "Inter",
        "border_radius": "14px",
    },
    "emerald_growth": {
        "bg_canvas": "#EAF7F1",
        "bg_card": "#FFFFFF",
        "bg_card_alt": "#D7EFE3",
        "text_primary": "#12372A",
        "text_secondary": "#557266",
        "accent_primary": "#1F9D68",
        "accent_soft": "#1F9D6826",
        "border_color": "#B9DBC8",
        "font_heading": "Montserrat",
        "font_body": "Inter",
        "border_radius": "16px",
    },
    "warm_terracotta": {
        "bg_canvas": "#F4EADD",
        "bg_card": "#FFF9F2",
        "bg_card_alt": "#EAD3BE",
        "text_primary": "#4A3327",
        "text_secondary": "#806958",
        "accent_primary": "#C06C47",
        "accent_soft": "#C06C4726",
        "border_color": "#D6BDA8",
        "font_heading": "Montserrat",
        "font_body": "Inter",
        "border_radius": "14px",
    },
    "cyber_violet": {
        "bg_canvas": "#17122B",
        "bg_card": "#251A45",
        "bg_card_alt": "#35245F",
        "text_primary": "#FAF7FF",
        "text_secondary": "#C7BCE2",
        "accent_primary": "#A78BFA",
        "accent_soft": "#A78BFA26",
        "border_color": "#4B3A78",
        "font_heading": "Montserrat",
        "font_body": "Inter",
        "border_radius": "16px",
    },
    "clean_slate": {
        "bg_canvas": "#EDF1F5",
        "bg_card": "#FFFFFF",
        "bg_card_alt": "#F7F9FB",
        "text_primary": "#1E293B",
        "text_secondary": "#667085",
        "accent_primary": "#3B82F6",
        "accent_soft": "#3B82F626",
        "border_color": "#D6DEE7",
        "font_heading": "Montserrat",
        "font_body": "Inter",
        "border_radius": "16px",
    },
    "sunset_pitch": {
        "bg_canvas": "#FFF9F5",
        "bg_card": "#FFFFFF",
        "bg_card_alt": "#FFE8DF",
        "text_primary": "#3A2019",
        "text_secondary": "#7A5A50",
        "accent_primary": "#F97316",
        "accent_soft": "#F9731626",
        "border_color": "#EFCDBF",
        "font_heading": "Montserrat",
        "font_body": "Inter",
        "border_radius": "12px",
    },
}


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    """Convert a 6-digit HEX color to an RGB tuple."""
    match = re.fullmatch(r"#([0-9A-Fa-f]{6})", hex_color)
    if not match:
        raise ValueError(f"Noto‘g‘ri HEX rang: {hex_color}")
    value = match.group(1)
    return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))


def get_theme(theme_id: str) -> dict[str, str]:
    """Return one theme token map, or raise a clear error for unknown IDs."""
    try:
        return dict(THEMES[theme_id])
    except KeyError as exc:
        raise KeyError(f"Noma’lum mavzu: {theme_id}") from exc


def get_theme_rgb(theme_id: str) -> dict[str, tuple[int, int, int] | str]:
    """Return theme tokens with color values converted to RGB tuples."""
    theme = get_theme(theme_id)
    result: dict[str, tuple[int, int, int] | str] = {}
    for name, value in theme.items():
        if name.startswith("border_radius") or name.startswith("font_"):
            result[name] = value
        elif len(value) in {7, 9} and value.startswith("#"):
            result[name] = hex_to_rgb(value[:7])
        else:
            result[name] = value
    return result
