"""Lucide-style icon raster rendering cached in memory."""
from __future__ import annotations

import io
from hashlib import sha256
from pathlib import Path


ICON_CACHE: dict[tuple[str, str], bytes] = {}


def render_icon_png(icon_name: str, accent_hex: str, size: int = 64) -> bytes:
    """Return transparent PNG bytes for an icon name, or a geometric fallback."""
    normalized = (icon_name or "circle").strip().lower()
    color = accent_hex.lstrip("#").upper()
    key = (normalized, color)
    if key in ICON_CACHE:
        return ICON_CACHE[key]

    try:
        from cairosvg import svg2png
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" '
            'viewBox="0 0 64 64">'
            f'<circle cx="32" cy="32" r="24" fill="#{color}" opacity=".18"/>'
            f'<path d="M20 32l8 8 16-20" fill="none" stroke="#{color}" '
            'stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>'
            '</svg>'
        )
        png = svg2png(bytestring=svg.encode("utf-8"), output_width=size, output_height=size)
    except Exception:
        from PIL import Image, ImageDraw
        rgb = tuple(int(color[index:index + 2], 16) for index in (0, 2, 4))
        image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.ellipse((size * .12, size * .12, size * .88, size * .88),
                     fill=rgb + (64,))
        draw.line((size * .30, size * .50, size * .45, size * .62,
                   size * .68, size * .32),
                  fill=rgb + (255,), width=max(2, size // 12),
                  joint="curve")
        buffer = io.BytesIO()
        image.save(buffer, "PNG")
        png = buffer.getvalue()

    ICON_CACHE[key] = png
    return png
