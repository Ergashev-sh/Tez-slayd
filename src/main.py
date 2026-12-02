"""Legacy polling entrypoint disabled; production uses the root WSGI adapter.

Alwaysdata site application path:
    /home/tez-slayd-bot/app/wsgi.py
Callable:
    application
"""


def main() -> None:
    raise RuntimeError(
        "Polling entrypoint src.main is disabled for production. "
        "Configure Alwaysdata to use wsgi.py:application."
    )


if __name__ == "__main__":
    main()
