"""Optional Pexels image retrieval with strict host, size and image validation.

The provider is disabled unless PEXELS_API_KEY is configured. Returned credits
are retained for the generated presentation's speaker notes.
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from visual_engine import MAX_IMAGE_BYTES, normalize_generated_image

logger = logging.getLogger("tez-slayd.licensed_images")

PEXELS_API = "https://api.pexels.com/v1/search"
ALLOWED_IMAGE_HOSTS = {"images.pexels.com"}
MAX_SEARCH_RESPONSE_BYTES = 1 * 1024 * 1024


@dataclass(frozen=True)
class LicensedImage:
    image_bytes: bytes
    photographer: str
    photographer_url: str
    source_url: str


def _read_limited(response, limit: int) -> bytes:
    data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Pexels response exceeds the configured size limit.")
    return data


def _safe_image_url(value: str) -> bool:
    try:
        parsed = urlparse(value)
    except Exception:
        return False
    return (
        parsed.scheme == "https"
        and parsed.hostname in ALLOWED_IMAGE_HOSTS
        and not parsed.username
        and not parsed.password
    )


def search_pexels_image(api_key: str, query: str, timeout: float = 15.0) -> LicensedImage | None:
    """Fetch one Pexels image and its attribution; return None on provider failure."""
    if not api_key or not query or not str(query).strip():
        return None
    search_term = " ".join(str(query).split())[:120]
    search_url = PEXELS_API + "?" + urlencode({
        "query": search_term,
        "per_page": 5,
        "orientation": "landscape",
    })
    try:
        request = Request(search_url, headers={
            "Authorization": api_key,
            "Accept": "application/json",
            "User-Agent": "TezSlayd/1.0",
        })
        with urlopen(request, timeout=timeout) as response:
            search_final = urlparse(response.geturl())
            if search_final.scheme != "https" or search_final.hostname != "api.pexels.com":
                raise ValueError("Pexels API redirected to a non-approved host.")
            if response.getcode() != 200:
                raise ValueError(f"Pexels search returned HTTP {response.getcode()}.")
            payload = json.loads(_read_limited(response, MAX_SEARCH_RESPONSE_BYTES).decode("utf-8"))
        photos = payload.get("photos", []) if isinstance(payload, dict) else []
        if not isinstance(photos, list):
            return None
        for photo in photos:
            if not isinstance(photo, dict):
                continue
            sources = photo.get("src") or {}
            image_url = sources.get("large") or sources.get("large2x") or sources.get("original")
            if not isinstance(image_url, str) or not _safe_image_url(image_url):
                continue
            image_request = Request(image_url, headers={
                "Accept": "image/jpeg,image/png,image/webp",
                "User-Agent": "TezSlayd/1.0",
            })
            with urlopen(image_request, timeout=timeout) as image_response:
                final_url = image_response.geturl()
                if not _safe_image_url(final_url):
                    raise ValueError("Pexels image redirected to a non-approved host.")
                if image_response.getcode() != 200:
                    continue
                content_type = image_response.headers.get("Content-Type", "").split(";")[0].lower()
                if content_type not in {"image/jpeg", "image/png", "image/webp"}:
                    continue
                image_bytes = _read_limited(image_response, MAX_IMAGE_BYTES)
            normalized = normalize_generated_image(image_bytes, aspect_ratio=1.13)
            photographer = str(photo.get("photographer") or "Pexels contributor")[:120]
            photographer_url = str(photo.get("photographer_url") or "")[:500]
            source_url = str(photo.get("url") or "")[:500]
            return LicensedImage(
                image_bytes=normalized,
                photographer=photographer,
                photographer_url=photographer_url,
                source_url=source_url,
            )
    except Exception:
        logger.warning("Pexels image retrieval skipped.", exc_info=True)
    return None


def configured_pexels_image(query: str) -> LicensedImage | None:
    """Use the optional provider only when an administrator configured its key."""
    return search_pexels_image(os.getenv("PEXELS_API_KEY", "").strip(), query)
