"""Compatibility entry point for the complete legacy Tez Slayd bot.

The production WSGI site uses :mod:`src.webhook_app`. This module is the
optional polling entry point for local development and must start the same
fully featured dispatcher rather than a reduced placeholder router.
"""

from bot import main as legacy_main


def main() -> None:
    """Start the complete bot using the legacy polling dispatcher."""
    legacy_main()


if __name__ == "__main__":
    main()
