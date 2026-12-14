"""Optional, bounded Pixabay image retrieval for slide decks."""
from __future__ import annotations

import asyncio
import base64
import io
import logging
import re
import shutil
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, ImageOps

log = logging.getLogger("tez-slayd.images")
PIXABAY_SEARCH_URL = "https://pixabay.com/api/"
_TIMEOUT = httpx.Timeout(7.0, connect=3.0)
_MAX_IMAGE_BYTES = 8 * 1024 * 1024


class _JobImageDirectory:
    """Small cleanup handle for the deterministic per-order temporary folder."""

    def __init__(self, path: Path):
        self.name = str(path)
        self.path = path

    def cleanup(self) -> None:
        shutil.rmtree(self.path, ignore_errors=True)


def _valid_query(value: Any) -> str:
    query = re.sub(r"[^A-Za-z0-9 -]", " ", str(value or ""))
    words = query.split()
    if not 2 <= len(words) <= 4:
        return ""
    return " ".join(words)


def _prepare_image(payload: bytes, destination: Path) -> tuple[str, str]:
    with Image.open(io.BytesIO(payload)) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
        if image.width > 1200:
            height = max(1, round(image.height * 1200 / image.width))
            image = image.resize((1200, height), Image.Resampling.LANCZOS)
        output = io.BytesIO()
        image.save(output, format="JPEG", quality=84, optimize=True, progressive=True)
    data = output.getvalue()
    destination.write_bytes(data)
    encoded = base64.b64encode(data).decode("ascii")
    return str(destination), f"data:image/jpeg;base64,{encoded}"


async def fetch_slide_images(slides: list[Any], api_key: str, order_id: int | str):
    """Fetch unique horizontal Pixabay photos concurrently; failures are non-fatal.

    Search requests use the documented Pixabay API query contract and at most
    five searches/downloads run concurrently. Every slide has a bounded
    deadline and partial successes are retained.
    """
    queries = [
        (index, query)
        for index, slide in enumerate(slides)
        if (query := _valid_query(getattr(slide, "image_query", "")))
    ]
    temp_root = Path("/tmp/tezslayd_images")
    temp_root.mkdir(parents=True, exist_ok=True)
    safe_job_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(order_id))[:80] or "job"
    root = temp_root / safe_job_id
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True, exist_ok=True)
    temp_dir = _JobImageDirectory(root)
    if not api_key or not queries:
        return {}, temp_dir

    semaphore = asyncio.Semaphore(5)
    used_image_ids: set[int] = set()
    id_lock = asyncio.Lock()

    async with httpx.AsyncClient(timeout=_TIMEOUT, follow_redirects=True) as client:
        async def retrieve(index: int, query: str):
            async with semaphore:
                try:
                    response = await client.get(
                        PIXABAY_SEARCH_URL,
                        params={
                            "key": api_key,
                            "q": query,
                            "image_type": "photo",
                            "orientation": "horizontal",
                            "per_page": 3,
                        },
                    )
                    response.raise_for_status()
                    hits = response.json().get("hits", [])
                    selected = None
                    for hit in hits:
                        image_id = hit.get("id")
                        if not isinstance(image_id, int):
                            continue
                        async with id_lock:
                            if image_id in used_image_ids:
                                continue
                            used_image_ids.add(image_id)
                        selected = hit
                        break
                    if not selected:
                        return index, None
                    image_url = selected.get("largeImageURL") or selected.get("webformatURL")
                    if not isinstance(image_url, str) or not image_url.startswith("https://"):
                        return index, None
                    image_response = await client.get(image_url)
                    image_response.raise_for_status()
                    if len(image_response.content) > _MAX_IMAGE_BYTES:
                        return index, None
                    path, data_uri = await asyncio.to_thread(
                        _prepare_image, image_response.content, root / f"slide-{index + 1}.jpg"
                    )
                    return index, {
                        "image_path": path,
                        "image_url": data_uri,
                        "photo_id": selected["id"],
                        "photographer": str(selected.get("user") or "")[:120],
                        "source_url": str(selected.get("pageURL") or "")[:500],
                    }
                except Exception as exc:
                    log.warning("pixabay_image_unavailable slide=%s query=%r error=%s", index + 1, query, exc)
                    return index, None

        async def bounded_retrieve(index: int, query: str):
            try:
                return await asyncio.wait_for(retrieve(index, query), timeout=7.0)
            except asyncio.TimeoutError:
                log.warning("pixabay_image_timeout slide=%s query=%r", index + 1, query)
                return index, None

        results = await asyncio.gather(
            *(bounded_retrieve(index, query) for index, query in queries),
            return_exceptions=True,
        )
    images = {}
    for result in results:
        if isinstance(result, tuple) and result[1]:
            images[result[0]] = result[1]
        elif isinstance(result, Exception):
            log.warning("pixabay_task_failed error=%s", result)
    return images, temp_dir
