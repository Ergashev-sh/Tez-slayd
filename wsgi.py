"""Alwaysdata Python WSGI entrypoint for Tez Slayd."""
from webhook_app import app
from miniapp_routes import register_miniapp_routes

# Keep the existing webhook runtime and register the Mini App on the same Flask app.
register_miniapp_routes(app)

# In Alwaysdata, point the Python WSGI site to this repository's wsgi.py.
# The absolute filesystem path depends on the account and site configuration.
# Callable name: application
application = app
