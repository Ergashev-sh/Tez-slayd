"""Lightweight image lookup and cache for presentation slides."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen


def image_cache_key(query: str) -> str:
    return hashlib.sha256(query.strip().casefold().encode("utf-8")).hexdigest()[:20]


class ImageFetcher:
    def __init__(self, cache_dir: str | os.PathLike = "data/image_cache") -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._memory: dict[str, str] = {}

    def fetch(self, query: str, *, timeout: float = 8.0) -> str | None:
        key = image_cache_key(query)
        if key in self._memory:
            return self._memory[key]
        cache_file = self.cache_dir / f"{key}.txt"
        if cache_file.exists():
            url = cache_file.read_text(encoding="utf-8").strip()
            self._memory[key] = url
            return url

        url = self._fetch_unsplash(query, timeout=timeout)
        if url:
            cache_file.write_text(url, encoding="utf-8")
            self._memory[key] = url
        return url

    def _fetch_unsplash(self, query: str, *, timeout: float) -> str | None:
        access_key = os.getenv("UNSPLASH_ACCESS_KEY", "").strip()
        if not access_key:
            return None
        endpoint = "https://api.unsplash.com/search/photos?" + urlencode({
            "query": query,
            "per_page": 1,
            "orientation": "landscape",
        })
        request_headers = {"Authorization": f"Client-ID {access_key}"}
        try:
            import json
            from urllib.request import Request

            with urlopen(
                Request(endpoint, headers=request_headers),
                timeout=timeout,
            ) as response:
                payload = json.loads(response.read().decode("utf-8"))
            results = payload.get("results") if isinstance(payload, dict) else None
            if not isinstance(results, list) or not results:
                return None
            urls = results[0].get("urls") if isinstance(results[0], dict) else None
            regular = urls.get("regular") if isinstance(urls, dict) else None
            if isinstance(regular, str) and regular.startswith("https://"):
                return regular
        except Exception:
            return None
        return None
