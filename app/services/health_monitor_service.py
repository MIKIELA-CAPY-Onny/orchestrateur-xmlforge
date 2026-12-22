"""
app/services/health_monitor_service.py
======================================
Superviseur de disponibilité : interroge périodiquement les instances
REST et SOAP déclarées dans le registre et met à jour leur statut.
"""

import asyncio
from typing import Any, Optional

from app.adapters.http_adapter import get_http_adapter
from app.adapters.soap_adapter import get_soap_adapter
from app.core.config import get_settings
from app.core.logging_config import get_logger
from app.db.repositories.registry_repo import RegistryRepository
from app.db.repositories.monitoring_repo import MonitoringRepository
from app.db.xmlforge_client import get_client

logger = get_logger("app.services.health_monitor")


class HealthMonitorService:
    """Superviseur des health checks des instances de microservices."""

    def __init__(
        self,
        registry_repo: Optional[RegistryRepository] = None,
        monitoring_repo: Optional[MonitoringRepository] = None,
    ):
        settings = get_settings()
        client = get_client()
        self.registry_repo = registry_repo or RegistryRepository(client)
        self.monitoring_repo = monitoring_repo or MonitoringRepository(client)
        self.interval_seconds = settings.HEALTH_CHECK_INTERVAL_SECONDS
        self.timeout_seconds = settings.HEALTH_CHECK_TIMEOUT_SECONDS
        self._running = False
        self._task: Optional[asyncio.Task] = None

    async def check_instance(self, instance: dict[str, Any], service_type: str) -> bool:
        """Vérifie la disponibilité d'une instance selon le protocole du service."""
        url = f"http://{instance['host']}:{instance['port']}"
        try:
            if (service_type or "").upper() == "SOAP":
                return await get_soap_adapter().health_check(url)
            return await get_http_adapter().health_check(url)
        except Exception as exc:
            logger.warning(f"Health check echoue pour {url} : {exc}")
            return False

    async def check_all_instances(self) -> list[dict[str, Any]]:
        """
        Interroge toutes les instances actives du registre et met à jour
        leur statut (UP/DOWN) ainsi que l'historique des health checks.
        """
        services = self.registry_repo.list_microservices(status="ACTIVE")
        results: list[dict[str, Any]] = []

        for svc in services:
            for instance in self.registry_repo.list_instances_by_microservice(int(svc["id"])):
                is_up = await self.check_instance(instance, svc.get("service_type", "REST"))
                new_status = "UP" if is_up else "DOWN"

                if instance.get("status") != new_status:
                    self.registry_repo.update_instance_status(int(instance["id"]), new_status)
                    logger.info(
                        f"Instance {instance.get('instance_code', instance['id'])} bascule "
                        f"{instance.get('status')} -> {new_status}"
                    )

                self.monitoring_repo.record_health_check(
                    instance_id=int(instance["id"]),
                    status=new_status,
                    latency_ms=None,
                )
                results.append(
                    {
                        "instance_id": int(instance["id"]),
                        "instance_code": instance.get("instance_code"),
                        "status": new_status,
                    }
                )
        return results

    async def _loop(self) -> None:
        """Boucle périodique de supervision exécutée en tâche de fond."""
        while self._running:
            try:
                await self.check_all_instances()
            except Exception as exc:
                logger.error(f"Erreur dans la boucle de supervision : {exc}")
            await asyncio.sleep(self.interval_seconds)

    def start(self) -> None:
        """Démarre la supervision périodique en arrière-plan."""
        if self._running:
            return
        self._running = True
        try:
            self._task = asyncio.get_running_loop().create_task(self._loop())
            logger.info("Supervision des health checks demarree.")
        except RuntimeError:
            self._running = False

    async def stop(self) -> None:
        """Arrête proprement la tâche de supervision."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None


def get_health_monitor_service() -> HealthMonitorService:
    """Restitue l'instance partagée du superviseur de santé."""
    global _health_monitor_instance
    try:
        return _health_monitor_instance  # type: ignore[name-defined]
    except NameError:
        _health_monitor_instance = HealthMonitorService()  # type: ignore[name-defined]
        return _health_monitor_instance  # type: ignore[name-defined]


__all__ = ["HealthMonitorService", "get_health_monitor_service"]
