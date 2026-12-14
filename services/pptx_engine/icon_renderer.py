"""Tiny in-memory Pillow icon badges for native PowerPoint cards."""
from __future__ import annotations
from io import BytesIO
from PIL import Image, ImageDraw


def render_icon_badge(name: str, accent_soft: str, accent_primary: str, size: int = 128) -> BytesIO:
    def rgba(value):
        value = str(value).lstrip("#")
        channels = tuple(int(value[i:i+2], 16) for i in (0, 2, 4))
        alpha = int(value[6:8], 16) if len(value) >= 8 else 255
        return channels + (alpha,)
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    pad = size // 12
    draw.rounded_rectangle((pad, pad, size-pad, size-pad), radius=size//5, fill=rgba(accent_soft))
    color = rgba(accent_primary)[:3]
    width = max(4, size // 22)
    key = str(name or "").casefold()
    cx = cy = size // 2
    if key == "target":
        for radius in (size//3, size//5, size//14):
            draw.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), outline=color, width=width)
    elif key == "chart":
        draw.line((size//4, size*3//4, size//4, size//4, size*3//4, size*3//4), fill=color, width=width)
        draw.line((size//3, size*2//3, size//2, size//2, size*2//3, size//3), fill=color, width=width)
    elif key == "users":
        for x in (size*2//5, size*3//5):
            draw.ellipse((x-size//12, size//4, x+size//12, size//4+size//6), outline=color, width=width)
        draw.arc((size//4, size//2, size*3//4, size), 180, 360, fill=color, width=width)
    elif key == "globe":
        draw.ellipse((size//4, size//4, size*3//4, size*3//4), outline=color, width=width)
        draw.arc((size*3//8, size//4, size*5//8, size*3//4), 90, 270, fill=color, width=width)
        draw.line((size//4, cy, size*3//4, cy), fill=color, width=width)
    else:
        draw.line((cx, size//4, cx, size*3//4), fill=color, width=width)
        draw.line((size//4, cy, size*3//4, cy), fill=color, width=width)
        draw.ellipse((cx-size//5, cy-size//5, cx+size//5, cy+size//5), outline=color, width=width)
    output = BytesIO()
    image.save(output, format="PNG", optimize=True)
    output.seek(0)
    return output
