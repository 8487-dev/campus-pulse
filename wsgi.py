"""Production entry point for a WSGI server."""
from app import app, bootstrap_club, init_db

init_db()
bootstrap_club()
