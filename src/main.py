"""Legacy polling entrypoint disabled; production uses the root WSGI adapter.

Alwaysdata site application path:
    /home/tez-slayd-bot/app/wsgi.py
Callable:
    application
"""

raise RuntimeError(
    "Polling entrypoint src.main is disabled for production. "
    "Configure Alwaysdata to use wsgi.py:application."
)
