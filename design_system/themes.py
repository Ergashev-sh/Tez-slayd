"""Canonical eight-theme design tokens shared by HTML preview and native PPTX."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from types import MappingProxyType


@dataclass(frozen=True, slots=True)
class ThemeConfig:
    id: str
    name: str
    bg_canvas: str
    bg_card: str
    bg_card_alt: str
    text_primary: str
    text_secondary: str
    accent_primary: str
    accent_soft: str
    border_color: str
    font_heading: str = "Inter"
    font_body: str = "Inter"
    border_radius: str = "16px"

    def as_dict(self) -> dict[str, str]:
        return {key: str(value) for key, value in asdict(self).items()}


def _theme(id: str, name: str, canvas: str, card: str, alt: str,
           primary: str, secondary: str, accent: str, border: str,
           heading: str = "Inter", body: str = "Inter", radius: str = "16px") -> ThemeConfig:
    return ThemeConfig(id, name, canvas, card, alt, primary, secondary, accent,
                       f"{accent}26", border, heading, body, radius)


_THEMES = {
    "midnight_tech": _theme("midnight_tech", "Midnight Tech", "#0B1120", "#1E293B", "#26364D", "#F8FAFC", "#CBD5E1", "#38BDF8", "#334155", "Space Grotesk", "Inter"),
    "minimal_editorial": _theme("minimal_editorial", "Minimal Editorial", "#FAF9F6", "#FFFFFF", "#F1F0EC", "#18181B", "#52525B", "#4F46E5", "#E4E4E7", "Playfair Display", "Inter"),
    "corporate_royal": _theme("corporate_royal", "Corporate Royal", "#0F172A", "#1E293B", "#27364B", "#F8FAFC", "#CBD5E1", "#F59E0B", "#475569", "Manrope", "Inter"),
    "emerald_growth": _theme("emerald_growth", "Emerald Growth", "#F0FDF4", "#FFFFFF", "#DCFCE7", "#14532D", "#3F6650", "#059669", "#BBF7D0", "Manrope", "Inter"),
    "warm_terracotta": _theme("warm_terracotta", "Warm Terracotta", "#FDF8F6", "#FFFFFF", "#FCEDE5", "#292524", "#78716C", "#EA580C", "#FED7AA", "DM Sans", "Inter"),
    "cyber_violet": _theme("cyber_violet", "Cyber Violet", "#130924", "#22123E", "#301A50", "#FAF5FF", "#D8B4FE", "#A855F7", "#4C1D95", "Space Grotesk", "Inter"),
    "clean_slate": _theme("clean_slate", "Clean Slate", "#F1F5F9", "#FFFFFF", "#E2E8F0", "#0F172A", "#475569", "#2563EB", "#CBD5E1", "Manrope", "Inter"),
    "sunset_pitch": _theme("sunset_pitch", "Sunset Pitch", "#FFFFFF", "#FFF1F2", "#FFE4E6", "#4C0519", "#881337", "#E11D48", "#FECDD3", "DM Sans", "Inter"),
}

ALIASES = {
    "midnight": "midnight_tech", "tech": "midnight_tech", "dark": "midnight_tech",
    "editorial": "minimal_editorial", "minimal": "minimal_editorial",
    "minimalist-light": "minimal_editorial", "academic-blue": "corporate_royal",
    "professional": "corporate_royal", "business-pro": "corporate_royal",
    "corporate": "corporate_royal", "royal-indigo": "cyber_violet",
    "emerald": "emerald_growth", "nature": "emerald_growth", "emerald-edu": "emerald_growth",
    "warm": "warm_terracotta", "terracotta": "warm_terracotta",
    "clean": "clean_slate", "modern": "clean_slate", "swiss": "clean_slate",
    "sunset": "sunset_pitch", "creative": "sunset_pitch",\n    "civic": "corporate_royal", "dynamic": "cyber_violet", "executive": "corporate_royal",\n    "general": "cyber_violet", "horizon": "warm_terracotta", "landmark": "minimal_editorial",\n    "momentum": "clean_slate", "mosaic": "sunset_pitch", "nova": "clean_slate",\n    "pulse": "midnight_tech", "signal": "sunset_pitch", "standard": "emerald_growth",\n    "swift": "midnight_tech", "verdant": "emerald_growth",
}
THEMES = MappingProxyType(_THEMES)


def get_theme(theme_id: str | None = None) -> ThemeConfig:
    """Resolve canonical IDs and legacy catalog names with a safe default."""
    key = str(theme_id or "").strip().casefold().replace(" ", "_")
    key = ALIASES.get(key, key)
    return _THEMES.get(key, _THEMES["clean_slate"])


def list_themes() -> tuple[ThemeConfig, ...]:
    return tuple(_THEMES.values())
