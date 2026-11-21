"""uWSGI entry point for the Tez Slayd Flask application."""
from webhook_app import app

# uWSGI's conventional WSGI callable name.
application = app
