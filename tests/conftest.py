"""
tests/conftest.py
=================
Configuration et fixtures partagées pour la suite de tests automatisés.
"""

import os
from typing import Any, Optional
from unittest.mock import MagicMock

# Configuration de l'environnement de test
os.environ["ENVIRONMENT"] = "testing"
os.environ["LOG_LEVEL"] = "ERROR"
os.environ["AUDIT_LOG_ENABLED"] = "false"
os.environ["APP_SECRET_KEY"] = "test-secret-key-32-characters-long-min!"

from starlette.testclient import TestClient

import app.db.xmlforge_client as xmlforge_client_module

from app.db.xmlforge_client import XmlForgeClient


def _get_mock_client() -> XmlForgeClient:
    """Remplace la connexion TCP reelle par le client en memoire pendant les tests."""
    return MockXmlForgeClient()


# Patch avant l'import de l'application : tous les modules qui font
# "from app.db.xmlforge_client import get_client" recevront le mock.
xmlforge_client_module.get_client = _get_mock_client

from app.main import app  # noqa: E402


class MockXmlForgeClient(XmlForgeClient):
    """Client XMLForge simulé en mémoire pour les tests unitaires isolés."""

    def __init__(self):
        self._connected = True

    def check_health(self) -> dict[str, Any]:
        return {"connected": True, "database": "Orchestrateur_Test", "latency_ms": 0.5}

    def fetch_all(self, query: str) -> list[dict[str, Any]]:
        query_upper = query.upper()
        if "FROM ROLES" in query_upper:
            return [
                {"id": 1, "name": "ADMIN", "description": "Administrateur"},
                {"id": 2, "name": "PROVIDER", "description": "Fournisseur"},
                {"id": 3, "name": "CONSUMER", "description": "Consommateur"},
                {"id": 4, "name": "SUPERVISOR", "description": "Superviseur"},
            ]
        if "FROM SERVICE_CATEGORIES" in query_upper:
            return [
                {"id": 1, "name": "Authentification", "description": "Services d'identite"},
                {"id": 2, "name": "Paiement", "description": "Passerelles bancaires"},
                {"id": 3, "name": "Catalogue", "description": "Articles et stocks"},
            ]
        return []

    def fetch_one(self, query: str) -> Optional[dict[str, Any]]:
        rows = self.fetch_all(query)
        return rows[0] if rows else None

    def execute(self, query: str) -> dict[str, Any]:
        return {"status": "SUCCESS", "affected_rows": 1}

    def insert(self, query: str) -> int:
        return 1001


def get_test_client() -> TestClient:
    """Fournit un client HTTP de test synchronisé avec l'application FastAPI."""
    return TestClient(app)