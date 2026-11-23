"""Ensure the optional polling entry point uses the complete bot."""

import unittest
from unittest.mock import patch

import src.main


class MainEntrypointTests(unittest.TestCase):
    def test_main_delegates_to_complete_legacy_bot(self):
        with patch("src.main.legacy_main") as legacy_main:
            src.main.main()
        legacy_main.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
