"""WSGI entry point for Gunicorn / Vercel Python runtime."""

import os

from app import create_app

app = create_app(os.getenv("FLASK_ENV") or os.getenv("ENV") or "production")
