"""Memory-only image compression helpers for presentation exports."""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image


MAX_IMAGE_WIDTH = 1280
MAX_IMAGE_HEIGHT = 720


def compress_image_bytes(data: bytes, *, quality: int = 82) -> bytes:
    with Image.open(io.BytesIO(data)) as image:
        image.load()
        image.thumbnail((MAX_IMAGE_WIDTH, MAX_IMAGE_HEIGHT), Image.Resampling.LANCZOS)
        if image.mode not in {"RGB", "L"}:
            image = image.convert("RGB")
        output = io.BytesIO()
        image.save(output, format="JPEG", quality=max(1, min(100, quality)), optimize=True)
        return output.getvalue()


def compress_image_file(path: str | Path, *, quality: int = 82) -> bytes:
    return compress_image_bytes(Path(path).read_bytes(), quality=quality)
