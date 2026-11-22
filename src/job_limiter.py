"""Runtime-adjustable asyncio concurrency limiter for expensive jobs."""
from __future__ import annotations

import asyncio


class AsyncJobLimiter:
    """Limit concurrent jobs; the limit can be changed while the app is running."""

    def __init__(self, limit: int) -> None:
        if limit < 1:
            raise ValueError("limit kamida 1 bo‘lishi kerak.")
        self.limit = limit
        self._active = 0
        self._waiting = 0
        self._condition = asyncio.Condition()

    @property
    def active(self) -> int:
        return self._active

    @property
    def waiting(self) -> int:
        return self._waiting

    async def set_limit(self, limit: int) -> None:
        if limit < 1:
            raise ValueError("limit kamida 1 bo‘lishi kerak.")
        async with self._condition:
            self.limit = limit
            self._condition.notify_all()

    async def __aenter__(self) -> "AsyncJobLimiter":
        async with self._condition:
            self._waiting += 1
            try:
                await self._condition.wait_for(lambda: self._active < self.limit)
                self._active += 1
            finally:
                self._waiting -= 1
        return self

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        async with self._condition:
            self._active -= 1
            self._condition.notify_all()
