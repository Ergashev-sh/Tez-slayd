"""Small asyncio concurrency limiter for expensive background jobs."""
from __future__ import annotations

import asyncio


class AsyncJobLimiter:
    """Limit concurrent jobs without blocking the event loop."""

    def __init__(self, limit: int) -> None:
        if limit < 1:
            raise ValueError("limit kamida 1 bo‘lishi kerak.")
        self.limit = limit
        self._semaphore = asyncio.Semaphore(limit)

    async def __aenter__(self) -> "AsyncJobLimiter":
        await self._semaphore.acquire()
        return self

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        self._semaphore.release()
