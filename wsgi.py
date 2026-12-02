"""Alwaysdata Python WSGI entrypoint for Tez Slayd."""
from webhook_app import app

# Alwaysdata Python WSGI application path:
# /home/tez-slayd-bot/app/wsgi.py
# Callable name: application
application = app
