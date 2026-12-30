"""Production WSGI entry point for Gunicorn / uWSGI: `gunicorn wsgi:app`."""

from app import create_app

app = create_app("production")
