"""
app/adapters/http_adapter.py
============================
Adaptateur réseau asynchrone pour les microservices REST (HTTP/JSON).
"""

from typing import Any, Optional, Union

import httpx

from app.adapters.base_adapter import BaseAdapter
from app.core.config import get_settings
from app.core.exceptions import RestAdapterError, TimeoutError
from app.core.logging_config import get_logger

logger = get_logger("app.adapters.http")
settings = get_settings()


class HttpAdapter(BaseAdapter):
    """Client HTTP asynchrone avec gestion de pool de connexions et reprise sur erreur."""

    def __init__(self, timeout: Optional[float] = None):
        super().__init__(timeout=timeout or settings.ADAPTER_HTTP_TIMEOUT)
        self._client: Optional[httpx.AsyncClient] = None

    def _get_client(self) -> httpx.AsyncClient:
        """Initialise ou restitue le client HTTP asynchrone partagé."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.default_timeout, connect=5.0),
                verify=settings.ADAPTER_VERIFY_TLS,
                follow_redirects=True,
                limits=httpx.Limits(max_keepalive_connections=20, max_connections=100),
            )
        return self._client

    async def request(
        self,
        method: str,
        url: str,
        json_data: Optional[Union[dict[str, Any], list[Any]]] = None,
        data: Optional[Any] = None,
        params: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
        timeout: Optional[float] = None,
    ) -> Any:
        """
        Exécute une requête HTTP asynchrone et renvoie la réponse analysée (JSON ou texte).
        """
        client = self._get_client()
        req_timeout = timeout if timeout is not None else self.default_timeout

        req_headers = {"User-Agent": f"Orchestrateur-XMLForge/{settings.APP_NAME}"}
        if headers:
            req_headers.update(headers)

        try:
            response = await client.request(
                method=method.upper(),
                url=url,
                json=json_data,
                data=data,
                params=params,
                headers=req_headers,
                timeout=req_timeout,
            )

            # Gestion des erreurs de statut HTTP
            if response.status_code >= 400:
                error_body = response.text
                logger.warning(
                    f"Erreur HTTP {response.status_code} sur [{method.upper()} {url}] : {error_body[:200]}"
                )
                raise RestAdapterError(
                    message=f"Le service distant a repondu avec le statut HTTP {response.status_code}.",
                    http_status=response.status_code,
                    response_body=error_body,
                )

            # Analyse de la réponse JSON si applicable
            content_type = response.headers.get("content-type", "")
            if "application/json" in content_type:
                try:
                    return response.json()
                except Exception:
                    return response.text

            return response.text

        except httpx.TimeoutException as exc:
            logger.error(f"Timeout lors de l'appel HTTP vers {url} : {exc}")
            raise TimeoutError(f"Délai d'attente dépassé lors de l'appel REST vers {url}.") from exc

        except httpx.RequestError as exc:
            logger.error(f"Erreur de communication reseau vers {url} : {exc}")
            raise RestAdapterError(f"Échec de connexion au service REST : {str(exc)}") from exc

    async def get(self, url: str, params: Optional[dict[str, Any]] = None, **kwargs: Any) -> Any:
        return await self.request("GET", url, params=params, **kwargs)

    async def post(self, url: str, json_data: Optional[Any] = None, **kwargs: Any) -> Any:
        return await self.request("POST", url, json_data=json_data, **kwargs)

    async def put(self, url: str, json_data: Optional[Any] = None, **kwargs: Any) -> Any:
        return await self.request("PUT", url, json_data=json_data, **kwargs)

    async def delete(self, url: str, **kwargs: Any) -> Any:
        return await self.request("DELETE", url, **kwargs)

    async def health_check(self, endpoint_url: str) -> bool:
        """Vérifie si le service REST répond avec un statut 2xx ou 3xx."""
        try:
            client = self._get_client()
            resp = await client.get(endpoint_url, timeout=3.0)
            return resp.status_code < 400
        except Exception:
            return False

    async def close(self) -> None:
        """Ferme proprement le client HTTP sous-jacent."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None


_http_adapter_instance: Optional[HttpAdapter] = None


def get_http_adapter() -> HttpAdapter:
    """Restitue l'instance partagée de l'adaptateur HTTP REST."""
    global _http_adapter_instance
    if _http_adapter_instance is None:
        _http_adapter_instance = HttpAdapter()
    return _http_adapter_instance