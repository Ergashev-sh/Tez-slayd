"""Hourly cleanup for temporary presentation exports and caches."""
from __future__ import annotations

import argparse
import time
from pathlib import Path


DEFAULT_ROOTS = (
    "generated",
    "tmp",
    "data/image_cache",
)
TEMP_SUFFIXES = {".pptx", ".pdf", ".tmp", ".png", ".jpg", ".jpeg", ".webp", ".txt"}


def cleanup_directory(root: Path, *, max_age_seconds: int = 3600) -> int:
    root = root.expanduser()
    if not root.is_dir():
        return 0
    cutoff = time.time() - max_age_seconds
    removed = 0
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() not in TEMP_SUFFIXES:
            continue
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
                removed += 1
        except FileNotFoundError:
            continue
    return removed


def cleanup_all(
    roots: tuple[str, ...] = DEFAULT_ROOTS,
    *,
    max_age_hours: float = 1.0,
) -> dict[str, int]:
    max_age_seconds = max(60, int(max_age_hours * 3600))
    return {
        root: cleanup_directory(Path(root), max_age_seconds=max_age_seconds)
        for root in roots
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Tez Slayd vaqtinchalik fayllarni tozalash")
    parser.add_argument("--max-age-hours", type=float, default=1.0)
    args = parser.parse_args()
    result = cleanup_all(max_age_hours=args.max_age_hours)
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
