"""
app/services/replica_service.py
===============================
Service de gestion des réplicas d'instances : déclaration de nouvelles
répliques horizontales, synchronisation des statuts et bascule rapide
(failover) vers un réplique saine.
"""

from typing import Any, Optional

from app.core.exceptions import NotFoundError, ValidationError
from app.core.logging_config import get_logger
from app.db.repositories.registry_repo import RegistryRepository
from app.db.xmlforge_client import get_client

logger = get_logger("app.services.replica")


class ReplicaService:
    """Gestionnaire de réplicas d'instances de microservices."""

    def __init__(self, registry_repo: Optional[RegistryRepository] = None):
        client = get_client()
        self.registry_repo = registry_repo or RegistryRepository(client)

    def list_replicas(self, microservice_id: int) -> list[dict[str, Any]]:
        """Liste toutes les instances (répliques) d'un microservice."""
        return self.registry_repo.list_instances_by_microservice(microservice_id)

    def register_replica(
        self,
        microservice_id: int,
        instance_code: str,
        host: str,
        port: int,
        weight: int = 1,
    ) -> dict[str, Any]:
        """
        Déclare une nouvelle réplique pour un microservice et la démarre en statut UP.
        Le code d'instance doit être unique pour ce microservice.
        """
        if not instance_code or not host or port <= 0:
            raise ValidationError("Parametres de replique invalides (code, hote, port requis).")

        existing = self.registry_repo.list_instances_by_microservice(microservice_id)
        if any(i.get("instance_code") == instance_code for i in existing):
            raise ValidationError(f"La replique '{instance_code}' existe deja pour ce microservice.")

        created = self.registry_repo.create_service_instance(
            microservice_id=microservice_id,
            instance_code=instance_code,
            host=host,
            port=port,
            status="UP",
            weight=weight,
        )
        logger.info(f"Replique {instance_code} enregistree pour le service {microservice_id}.")
        return created

    def mark_replica_status(self, instance_id: int, status: str) -> None:
        """Met à jour le statut opérationnel d'une réplique (UP, DOWN, MAINTENANCE)."""
        normalized = (status or "").strip().upper()
        if normalized not in ("UP", "DOWN", "MAINTENANCE"):
            raise ValidationError(f"Statut de replique invalide : {status}")
        self.registry_repo.update_instance_status(instance_id, normalized)
        logger.info(f"Replique {instance_id} -> {normalized}")

    def failover(self, microservice_id: int, failed_instance_id: int) -> dict[str, Any]:
        """
        Bascule sur une réplique saine après la panne d'une instance :
        marque l'instance défaillante DOWN et restitue une instance UP disponible.
        """
        self.mark_replica_status(failed_instance_id, "DOWN")
        replicas = [
            r
            for r in self.list_replicas(microservice_id)
            if r.get("status") == "UP" and int(r["id"]) != failed_instance_id
        ]
        if not replicas:
            raise NotFoundError(
                f"Aucune replique saine disponible pour le microservice {microservice_id}."
            )
        target = sorted(replicas, key=lambda x: int(x["id"]))[0]
        logger.info(
            f"Failover : instance {failed_instance_id} -> replique {target['instance_code']}."
        )
        return target


def get_replica_service() -> ReplicaService:
    """Restitue l'instance partagée du service de réplicas."""
    global _replica_instance
    try:
        return _replica_instance  # type: ignore[name-defined]
    except NameError:
        _replica_instance = ReplicaService()  # type: ignore[name-defined]
        return _replica_instance  # type: ignore[name-defined]


__all__ = ["ReplicaService", "get_replica_service"]
