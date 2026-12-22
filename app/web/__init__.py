"""
app/web/__init__.py
===================
Point d'entrée du package Web Jinja2. Exporte le routeur Web principal.
"""

from app.web.routes import web_router

__all__ = ["web_router"]