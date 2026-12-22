"""
app/core/__init__.py
====================
Point d'entrée du package noyau : configuration, exceptions, journalisation,
permissions RBAC et utilitaires de sécurité.
"""

from app.core.config import BASE_DIR, Settings, get_settings
from app.core.exceptions import AppException

__all__ = [
    "BASE_DIR",
    "Settings",
    "get_settings",
    "AppException",
]
