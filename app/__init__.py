"""
app/__init__.py
===============
Package racine de l'application Orchestrateur XMLForge.
"""

from app.main import app, create_app

__version__ = "1.0.0"
__all__ = ["app", "create_app", "__version__"]