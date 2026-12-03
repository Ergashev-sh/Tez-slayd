"""Regression tests for Mini App generation task arguments."""

import asyncio
import unittest
from unittest.mock import AsyncMock, patch

import miniapp_routes


class MiniAppGenerationTaskTests(unittest.TestCase):
    def test_generation_task_passes_template_id_and_name(self) -> None:
        with patch.object(
            miniapp_routes,
            "_generate_and_deliver",
            new_callable=AsyncMock,
        ) as generate:
            coroutine = miniapp_routes._create_generation_task(
                17, 12345, "Sun'iy intellekt", 12, "academic-blue"
            )
            asyncio.run(coroutine)

        generate.assert_awaited_once_with(
            17,
            12345,
            "Sun'iy intellekt",
            12,
            "academic-blue",
            "Akademik Ko‘k",
        )

    def test_unknown_template_is_rejected_before_scheduling(self) -> None:
        with patch.object(
            miniapp_routes,
            "_generate_and_deliver",
            new_callable=AsyncMock,
        ) as generate:
            with self.assertRaises(ValueError):
                miniapp_routes._create_generation_task(
                    17, 12345, "Sun'iy intellekt", 12, "missing-template"
                )

        generate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
