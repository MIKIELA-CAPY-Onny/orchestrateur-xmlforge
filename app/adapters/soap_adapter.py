"""
app/adapters/soap_adapter.py
============================
Adaptateur réseau pour les microservices SOAP avec support WSDL et enveloppes XML.
"""

from typing import Any, Optional

import httpx
from lxml import etree

from app.adapters.base_adapter import BaseAdapter
from app.core.config import get_settings
from app.core.exceptions import SoapAdapterError, SoapFaultError, TimeoutError
from app.core.logging_config import get_logger

logger = get_logger("app.adapters.soap")
settings = get_settings()

SOAP_ENV_NS = "http://schemas.xmlsoap.org/soap/envelope/"
SOAP_NAMESPACES = {
    "soapenv": SOAP_ENV_NS,
    "xsd": "http://www.w3.org/2001/XMLSchema",
    "xsi": "http://www.w3.org/2001/XMLSchema-instance",
}


class SoapAdapter(BaseAdapter):
    """Client SOAP avec génération d'enveloppes XML et gestion des fautes SOAP."""

    def __init__(self, timeout: Optional[float] = None):
        super().__init__(timeout=timeout or settings.ADAPTER_SOAP_TIMEOUT)
        self._http_client: Optional[httpx.AsyncClient] = None

    def _get_http_client(self) -> httpx.AsyncClient:
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.default_timeout, connect=5.0),
                verify=settings.ADAPTER_VERIFY_TLS,
            )
        return self._http_client

    async def call_operation(
        self,
        endpoint_url: str,
        operation_name: str,
        parameters: dict[str, Any],
        target_namespace: str = "http://orchestrateur.local/pay",
        soap_action: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> dict[str, Any]:
        """
        Construit et transmet un message SOAP 1.1 vers le point de terminaison spécifié.
        Analyse et désérialise le corps de la réponse XML en dictionnaire Python.
        """
        envelope_xml = self._build_soap_envelope(
            operation_name=operation_name,
            parameters=parameters,
            target_namespace=target_namespace,
        )

        headers = {
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": soap_action or f'"{target_namespace}/{operation_name}"',
        }

        client = self._get_http_client()
        req_timeout = timeout if timeout is not None else self.default_timeout

        try:
            response = await client.post(
                url=endpoint_url,
                content=envelope_xml.encode("utf-8"),
                headers=headers,
                timeout=req_timeout,
            )

            return self._parse_soap_response(response.content, response.status_code)

        except httpx.TimeoutException as exc:
            logger.error(f"Timeout lors de l'appel SOAP vers {endpoint_url} : {exc}")
            raise TimeoutError(f"Délai d'attente dépassé lors de l'appel SOAP vers {endpoint_url}.") from exc

        except httpx.RequestError as exc:
            logger.error(f"Erreur de communication SOAP vers {endpoint_url} : {exc}")
            raise SoapAdapterError(f"Échec de connexion au service SOAP : {str(exc)}") from exc

    def _build_soap_envelope(
        self,
        operation_name: str,
        parameters: dict[str, Any],
        target_namespace: str,
    ) -> str:
        """Génère l'arbre XML complet d'une enveloppe SOAP 1.1 Document/Literal."""
        envelope = etree.Element(
            etree.QName(SOAP_ENV_NS, "Envelope"),
            nsmap={"soapenv": SOAP_ENV_NS, "tns": target_namespace},
        )
        etree.SubElement(envelope, etree.QName(SOAP_ENV_NS, "Header"))
        body = etree.SubElement(envelope, etree.QName(SOAP_ENV_NS, "Body"))

        # Opération dans le namespace cible
        op_elem = etree.SubElement(body, etree.QName(target_namespace, operation_name))

        def _append_params(parent: etree.Element, data: dict[str, Any]):
            for k, v in data.items():
                child = etree.SubElement(parent, k)
                if isinstance(v, dict):
                    _append_params(child, v)
                elif isinstance(v, list):
                    for item in v:
                        item_elem = etree.SubElement(child, "item")
                        if isinstance(item, dict):
                            _append_params(item_elem, item)
                        else:
                            item_elem.text = str(item)
                else:
                    child.text = str(v) if v is not None else ""

        _append_params(op_elem, parameters)
        return etree.tostring(envelope, encoding="utf-8", xml_declaration=True).decode("utf-8")

    def _parse_soap_response(self, xml_bytes: bytes, http_status: int) -> dict[str, Any]:
        """Analyse le document XML de réponse et extrait les données du Body ou la Faute SOAP."""
        if not xml_bytes or not xml_bytes.strip():
            if http_status >= 400:
                raise SoapAdapterError(f"Réponse HTTP {http_status} vide du service SOAP.")
            return {}

        try:
            parser = etree.XMLParser(recover=True, remove_blank_text=True)
            root = etree.fromstring(xml_bytes, parser=parser)
        except Exception as exc:
            raise SoapAdapterError(f"Impossible de parser la réponse XML SOAP : {exc}") from exc

        # Recherche de Faute SOAP
        fault = root.find(".//{http://schemas.xmlsoap.org/soap/envelope/}Fault")
        if fault is not None:
            code_elem = fault.find("faultcode")
            string_elem = fault.find("faultstring")
            detail_elem = fault.find("detail")

            fault_code = code_elem.text if code_elem is not None else "SOAP-ENV:Server"
            fault_string = string_elem.text if string_elem is not None else "Erreur SOAP inconnue"
            detail = etree.tostring(detail_elem, encoding="utf-8").decode("utf-8") if detail_elem is not None else None

            logger.warning(f"Faute SOAP detectee : [{fault_code}] {fault_string}")
            raise SoapFaultError(fault_code=fault_code, fault_string=fault_string, detail=detail)

        # Extraction du premier enfant du Body
        body = root.find(".//{http://schemas.xmlsoap.org/soap/envelope/}Body")
        if body is None or len(body) == 0:
            return {}

        resp_elem = body[0]
        return self._xml_element_to_dict(resp_elem)

    def _xml_element_to_dict(self, element: etree.Element) -> Any:
        """Convertit récursivement un élément XML SOAP en dictionnaire Python."""
        children = list(element)
        if not children:
            return element.text

        result: dict[str, Any] = {}
        for child in children:
            tag = child.tag.split("}")[-1]  # Nettoyage namespace
            val = self._xml_element_to_dict(child)

            if tag in result:
                if isinstance(result[tag], list):
                    result[tag].append(val)
                else:
                    result[tag] = [result[tag], val]
            else:
                result[tag] = val

        return result

    async def health_check(self, endpoint_url: str) -> bool:
        """Vérifie l'accessibilité du service SOAP."""
        try:
            client = self._get_http_client()
            resp = await client.get(endpoint_url, timeout=3.0)
            return resp.status_code in (200, 405, 500)
        except Exception:
            return False

    async def close(self) -> None:
        """Ferme proprement le client de transport HTTP."""
        if self._http_client and not self._http_client.is_closed:
            await self._http_client.aclose()
            self._http_client = None


_soap_adapter_instance: Optional[SoapAdapter] = None


def get_soap_adapter() -> SoapAdapter:
    """Restitue l'instance partagée de l'adaptateur SOAP."""
    global _soap_adapter_instance
    if _soap_adapter_instance is None:
        _soap_adapter_instance = SoapAdapter()
    return _soap_adapter_instance