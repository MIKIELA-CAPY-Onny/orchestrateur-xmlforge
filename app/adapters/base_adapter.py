"""
app/adapters/base_adapter.py
============================
Classe de base abstraite pour les adaptateurs de protocoles réseau (REST, SOAP).
"""

from abc import ABC, abstractmethod
from typing import Any, Optional

from app.core.config import get_settings
from app.core.logging_config import get_logger

logger = get_logger("app.adapters.base")
settings = get_settings()


class BaseAdapter(ABC):
    """Contrat de base pour l'invocation de microservices distants."""

    def __init__(self, timeout: Optional[float] = None):
        self.default_timeout = timeout or settings.ADAPTER_HTTP_TIMEOUT

    @abstractmethod
    async def health_check(self, endpoint_url: str) -> bool:
        """Vérifie la disponibilité opérationnelle d'un point de terminaison distant."""
        pass

    @abstractmethod
    async def close(self) -> None:
        """Libère les ressources et ferme les pools de connexions réseau."""
        pass