"""Alwaysdata Python WSGI entrypoint for Tez Slayd."""
from webhook_app import app
from miniapp_routes import register_miniapp_routes

# Keep the existing webhook runtime and register the Mini App on the same Flask app.
register_miniapp_routes(app)

# Alwaysdata Python WSGI application path:
# /home/tez-slayd-bot/app/wsgi.py
# Callable name: application
application = app
