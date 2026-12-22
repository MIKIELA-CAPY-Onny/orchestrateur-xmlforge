"""
app/services/load_balancer_service.py
=====================================
Service de répartition de charge (Load Balancing) entre les instances réseau actives.
"""

import random
from threading import Lock
from typing import Any, Optional

from app.core.exceptions import NotFoundError
from app.core.logging_config import get_logger
from app.db.repositories.policy_repo import PolicyRepository
from app.db.repositories.registry_repo import RegistryRepository
from app.db.xmlforge_client import get_client

logger = get_logger("app.services.load_balancer")


class LoadBalancerService:
    """Moteur de sélection d'instance par équilibrage de charge."""

    def __init__(
        self,
        registry_repo: Optional[RegistryRepository] = None,
        policy_repo: Optional[PolicyRepository] = None,
    ):
        client = get_client()
        self.registry_repo = registry_repo or RegistryRepository(client)
        self.policy_repo = policy_repo or PolicyRepository(client)
        self._rr_counters: dict[int, int] = {}
        self._lock = Lock()

    def select_instance(self, microservice_id: int) -> dict[str, Any]:
        """Sélectionne une instance saine (UP) pour le microservice cible."""
        instances = self.registry_repo.list_instances_by_microservice(microservice_id)
        up_instances = [i for i in instances if i.get("status") == "UP"]

        if not up_instances:
            raise NotFoundError(
                f"Aucune instance opérationnelle (UP) disponible pour le microservice ID {microservice_id}."
            )

        policy = self.policy_repo.get_active_lb_policy(microservice_id)
        policy_type = policy["policy_type"] if policy else "ROUND_ROBIN"

        if policy_type == "RANDOM":
            return random.choice(up_instances)

        elif policy_type == "WEIGHTED":
            weights = [max(1, int(i.get("weight", 1))) for i in up_instances]
            return random.choices(up_instances, weights=weights, k=1)[0]

        elif policy_type == "FAILOVER":
            # Sélectionne toujours la première instance saine ordonnée par identifiant
            return sorted(up_instances, key=lambda x: int(x["id"]))[0]

        else:
            # Algorithme ROUND_ROBIN par défaut
            with self._lock:
                idx = self._rr_counters.get(microservice_id, 0)
                selected = up_instances[idx % len(up_instances)]
                self._rr_counters[microservice_id] = (idx + 1) % len(up_instances)
                return selected


_lb_service_instance: Optional[LoadBalancerService] = None


def get_load_balancer_service() -> LoadBalancerService:
    global _lb_service_instance
    if _lb_service_instance is None:
        _lb_service_instance = LoadBalancerService()
    return _lb_service_instance