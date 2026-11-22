"""Tests for async job concurrency limiting."""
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

    def test_rejects_invalid_limit(self):
        with self.assertRaises(ValueError):
            AsyncJobLimiter(0)


if __name__ == "__main__":
    unittest.main()
