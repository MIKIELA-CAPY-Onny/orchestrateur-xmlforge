"""
app/services/retry_service.py
=============================
Service de reprise sur erreur (Retry) avec temporisation exponentielle asynchrone.
"""

import asyncio
from collections.abc import Callable
from typing import Any, Optional

from app.core.config import get_settings
from app.core.exceptions import AdapterError, TimeoutError
from app.core.logging_config import get_logger
from app.db.repositories.policy_repo import PolicyRepository
from app.db.xmlforge_client import get_client

logger = get_logger("app.services.retry")


class RetryService:
    """Gestionnaire de reprise sur panne pour les appels de microservices."""

    def __init__(self, policy_repo: Optional[PolicyRepository] = None):
        client = get_client()
        self.policy_repo = policy_repo or PolicyRepository(client)

    async def execute_with_retry(
        self,
        microservice_id: int,
        operation_func: Callable[[], Any],
        operation_name: str = "invoking_step",
    ) -> tuple[Any, int]:
        """
        Exécute une fonction asynchrone avec réessais selon la politique configurée.
        Renvoie un tuple (résultat, nombre_de_tentatives).
        """
        policy = self.policy_repo.get_active_retry_policy(microservice_id)
        max_attempts = int(policy["max_attempts"]) if policy else 3
        delay_ms = int(policy["delay_ms"]) if policy else 1000
        backoff = float(policy["backoff_factor"]) if policy else 1.5

        # Plafond rigide : meme si la politique en base demande plus,
        # aucun operation ne peut depasser ORCHESTRATOR_HARD_RETRY_CEILING tentatives.
        hard_ceiling = get_settings().ORCHESTRATOR_HARD_RETRY_CEILING
        if max_attempts > hard_ceiling:
            logger.warning(
                f"Politique de retry a {max_attempts} tentatives pour Service ID "
                f"{microservice_id} : plafonnee au plafond rigide de {hard_ceiling}."
            )
            max_attempts = hard_ceiling

        last_exception: Optional[Exception] = None

        for attempt in range(1, max_attempts + 1):
            try:
                if asyncio.iscoroutinefunction(operation_func):
                    res = await operation_func()
                else:
                    res = operation_func()
                return res, attempt

            except (AdapterError, TimeoutError, Exception) as exc:
                last_exception = exc
                logger.warning(
                    f"Echec tentative {attempt}/{max_attempts} pour [{operation_name}] "
                    f"sur Service ID {microservice_id} : {exc}"
                )

                if attempt < max_attempts:
                    current_delay = (delay_ms / 1000.0) * (backoff ** (attempt - 1))
                    await asyncio.sleep(current_delay)

        if last_exception:
            raise last_exception
        raise AdapterError(f"Échec de l'opération '{operation_name}' après {max_attempts} tentatives.")


def get_retry_service() -> RetryService:
    return RetryService()