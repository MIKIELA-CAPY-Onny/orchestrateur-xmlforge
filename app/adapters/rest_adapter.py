"""
app/adapters/rest_adapter.py
============================
Adaptateur REST de haut niveau : expose les appels métier vers les
microservices REST du registre (endpoints, health checks) en s'appuyant
sur le client HTTP asynchrone sous-jacent.
"""

from typing import Any, Optional

from app.adapters.http_adapter import HttpAdapter, get_http_adapter
from app.core.exceptions import RestAdapterError, ValidationError
from app.core.logging_config import get_logger

logger = get_logger("app.adapters.rest")


class RestAdapter:
    """Adaptateur orienté métier pour l'invocation de microservices REST."""

    def __init__(self, http_adapter: Optional[HttpAdapter] = None):
        self._http = http_adapter or get_http_adapter()

    async def call_endpoint(
        self,
        base_url: str,
        path: str,
        method: str = "GET",
        payload: Optional[Any] = None,
        params: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
        timeout: Optional[float] = None,
    ) -> Any:
        """
        Invoque un endpoint REST d'un microservice enregistré.
        Normalise le chemin relatif et choisit la méthode HTTP appropriée.
        """
        if not base_url:
            raise ValidationError("URL de base du microservice manquante pour l'appel REST.")

        route = path if path.startswith("/") else f"/{path}" if path else ""
        url = base_url.rstrip("/") + route

        normalized_method = (method or "GET").strip().upper()
        if normalized_method in ("POST", "PUT", "PATCH"):
            return await self._http.request(
                method=normalized_method,
                url=url,
                json_data=payload,
                params=params,
                headers=headers,
                timeout=timeout,
            )
        if payload is not None:
            logger.warning(f"Payload ignoré pour une requête {normalized_method} vers {url}.")
        return await self._http.request(
            method=normalized_method,
            url=url,
            params=params,
            headers=headers,
            timeout=timeout,
        )

    async def invoke_operation(
        self,
        base_url: str,
        operation_name: str,
        parameters: dict[str, Any],
        timeout: Optional[float] = None,
    ) -> Any:
        """
        Invoque une opération nommée du microservice : l'opération est traitée
        comme un chemin relatif appelé en POST avec le payload JSON.
        """
        return await self.call_endpoint(
            base_url=base_url,
            path=operation_name,
            method="POST" if parameters else "GET",
            payload=parameters or None,
            timeout=timeout,
        )

    async def health_check(self, base_url: str) -> bool:
        """Vérifie la disponibilité opérationnelle d'un microservice REST."""
        return await self._http.health_check(base_url)

    async def close(self) -> None:
        """Libère le client HTTP sous-jacent."""
        await self._http.close()


def get_rest_adapter() -> RestAdapter:
    """Restitue l'instance partagée de l'adaptateur REST métier."""
    global _rest_adapter_instance
    try:
        return _rest_adapter_instance  # type: ignore[name-defined]
    except NameError:
        _rest_adapter_instance = RestAdapter()  # type: ignore[name-defined]
        return _rest_adapter_instance  # type: ignore[name-defined]


__all__ = ["RestAdapter", "get_rest_adapter"]
