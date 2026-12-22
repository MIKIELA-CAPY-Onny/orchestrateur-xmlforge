"""
app/api/v1/__init__.py
======================
Package des routes FastAPI version 1 de l'orchestrateur.
"""

from app.api.v1.router import api_v1_router

__all__ = ["api_v1_router"]