"""Tests for runtime-adjustable async job concurrency limiting."""
import asyncio
import unittest

from src.job_limiter import AsyncJobLimiter


class AsyncJobLimiterTests(unittest.TestCase):
    def test_never_exceeds_configured_concurrency(self):
        limiter = AsyncJobLimiter(2)

        async def run_jobs():
            active = 0
            peak = 0

            async def job():
                nonlocal active, peak
                async with limiter:
                    active += 1
                    peak = max(peak, active)
                    await asyncio.sleep(0.01)
                    active -= 1

            await asyncio.gather(*(job() for _ in range(8)))
            return peak

        self.assertEqual(asyncio.run(run_jobs()), 2)

    def test_active_and_waiting_counters(self):
        limiter = AsyncJobLimiter(1)

        async def run_jobs():
            entered = asyncio.Event()
            release = asyncio.Event()

            async def first():
                async with limiter:
                    entered.set()
                    await release.wait()

            async def second():
                async with limiter:
                    return "done"

            one = asyncio.create_task(first())
            await entered.wait()
            two = asyncio.create_task(second())
            await asyncio.sleep(0)
            snapshot = (limiter.active, limiter.waiting)
            release.set()
            await asyncio.gather(one, two)
            return snapshot, limiter.active, limiter.waiting

        snapshot, active, waiting = asyncio.run(run_jobs())
        self.assertEqual(snapshot, (1, 1))
        self.assertEqual((active, waiting), (0, 0))

    def test_rejects_invalid_limit(self):
        with self.assertRaises(ValueError):
            AsyncJobLimiter(0)

    def test_limit_can_be_changed_at_runtime(self):
        limiter = AsyncJobLimiter(1)

        async def run_jobs():
            active = 0
            peak = 0
            started = asyncio.Event()

            async def job():
                nonlocal active, peak
                async with limiter:
                    active += 1
                    peak = max(peak, active)
                    started.set()
                    await asyncio.sleep(0.03)
                    active -= 1

            first = asyncio.create_task(job())
            await started.wait()
            await limiter.set_limit(3)
            await asyncio.gather(first, *(job() for _ in range(2)))
            return peak

        self.assertEqual(asyncio.run(run_jobs()), 3)


if __name__ == "__main__":
    unittest.main()
