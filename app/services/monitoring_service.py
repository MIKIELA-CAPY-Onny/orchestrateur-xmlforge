"""
app/services/monitoring_service.py
==================================
Service de surveillance globale, contrôles de santé réseau et métriques opérationnelles.
"""

from typing import Any, Optional

from app.core.logging_config import get_logger
from app.db.repositories.monitoring_repo import MonitoringRepository
from app.db.repositories.registry_repo import RegistryRepository
from app.db.xmlforge_client import XmlForgeClient, get_client

logger = get_logger("app.services.monitoring")


class MonitoringService:
    """Superviseur de l'état de santé et des performances de la plateforme."""

    def __init__(
        self,
        client: Optional[XmlForgeClient] = None,
        monitoring_repo: Optional[MonitoringRepository] = None,
        registry_repo: Optional[RegistryRepository] = None,
    ):
        self.client = client or get_client()
        self.monitoring_repo = monitoring_repo or MonitoringRepository(self.client)
        self.registry_repo = registry_repo or RegistryRepository(self.client)

    def check_overall_health(self) -> dict[str, Any]:
        """Évalue l'état de santé de la base XMLForge et des microservices."""
        db_health = self.client.check_health()
        stats = self.monitoring_repo.get_platform_stats()

        is_up = db_health["connected"] and (stats["instances_down"] == 0 or stats["instances_up"] > 0)

        return {
            "status": "UP" if is_up else "DEGRADED",
            "database_connected": db_health["connected"],
            "database_latency_ms": db_health["latency_ms"],
            "services_count": stats["total_services"],
            "instances_up": stats["instances_up"],
            "instances_down": stats["instances_down"],
        }

    def record_service_error(
        self,
        request_id: Optional[int],
        error_code: str,
        message: str,
        stack_trace: Optional[str] = None,
    ) -> None:
        """Enregistre une erreur d'exécution dans la base de données."""
        self.monitoring_repo.record_error_log(
            request_id=request_id,
            error_code=error_code,
            error_message=message,
            stack_trace=stack_trace,
        )


def get_monitoring_service() -> MonitoringService:
    return MonitoringService()