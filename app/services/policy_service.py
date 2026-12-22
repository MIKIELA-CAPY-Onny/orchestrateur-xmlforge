"""
app/services/policy_service.py
==============================
Service métier de gestion des politiques de Load Balancing, Retry et Routage.
"""

from typing import Any, Optional

from app.core.exceptions import NotFoundError, ValidationError
from app.core.logging_config import get_logger
from app.db.repositories.policy_repo import PolicyRepository
from app.db.repositories.registry_repo import RegistryRepository
from app.db.xmlforge_client import get_client

logger = get_logger("app.services.policy")


class PolicyService:
    """Service de gestion des politiques d'infrastructure et de routage."""

    def __init__(
        self,
        policy_repo: Optional[PolicyRepository] = None,
        registry_repo: Optional[RegistryRepository] = None,
    ):
        client = get_client()
        self.policy_repo = policy_repo or PolicyRepository(client)
        self.registry_repo = registry_repo or RegistryRepository(client)

    def set_load_balancing_policy(
        self,
        microservice_id: int,
        policy_type: str = "ROUND_ROBIN",
    ) -> int:
        """Définit la politique active de Load Balancing pour un microservice."""
        if not self.registry_repo.get_microservice_by_id(microservice_id):
            raise NotFoundError(f"Microservice ID {microservice_id} introuvable.")

        valid_types = ("ROUND_ROBIN", "WEIGHTED", "RANDOM", "LEAST_CONNECTIONS", "FAILOVER")
        if policy_type not in valid_types:
            raise ValidationError(f"Algorithme LB invalide : {policy_type}. Requis : {valid_types}.")

        lb_id = self.policy_repo.create_lb_policy(
            microservice_id=microservice_id,
            policy_type=policy_type,
            is_active=True,
        )
        return lb_id

    def set_retry_policy(
        self,
        microservice_id: int,
        max_attempts: int = 3,
        delay_ms: int = 1000,
        backoff_factor: float = 1.5,
    ) -> int:
        """Définit la politique active de réessai sur panne."""
        if not self.registry_repo.get_microservice_by_id(microservice_id):
            raise NotFoundError(f"Microservice ID {microservice_id} introuvable.")

        if not (1 <= max_attempts <= 10):
            raise ValidationError("Le nombre de tentatives doit être compris entre 1 et 10.")

        retry_id = self.policy_repo.create_retry_policy(
            microservice_id=microservice_id,
            max_attempts=max_attempts,
            delay_ms=delay_ms,
            backoff_factor=backoff_factor,
            is_active=True,
        )
        return retry_id

    def get_service_policies_bundle(self, microservice_id: int) -> dict[str, Any]:
        """Restitue l'ensemble des politiques actives associées à un service."""
        return {
            "load_balancing": self.policy_repo.get_active_lb_policy(microservice_id),
            "retry_policy": self.policy_repo.get_active_retry_policy(microservice_id),
            "routing_rules": self.policy_repo.list_routing_rules(microservice_id),
        }


def get_policy_service() -> PolicyService:
    return PolicyService()