"""
app/adapters/protocol_factory.py
================================
Fabrique de protocoles : sélectionne l'adaptateur réseau approprié
(REST/HTTP ou SOAP) selon le type de service déclaré dans le registre.
"""

from app.adapters.base_adapter import BaseAdapter
from app.adapters.http_adapter import HttpAdapter, get_http_adapter
from app.adapters.soap_adapter import SoapAdapter, get_soap_adapter


class ProtocolFactory:
    """Fabrique statique d'adaptateurs réseau par type de protocole."""

    @staticmethod
    def get_adapter(service_type: str) -> BaseAdapter:
        """
        Restitue l'adaptateur partagé correspondant au type de service.
        Types reconnus : 'REST'/'HTTP'/'JSON' -> HttpAdapter, 'SOAP'/'WSDL' -> SoapAdapter.
        """
        normalized = (service_type or "REST").strip().upper()
        if normalized in ("SOAP", "WSDL"):
            return get_soap_adapter()
        return get_http_adapter()

    @staticmethod
    def supported_protocols() -> list[str]:
        """Liste des protocoles pris en charge par la plateforme."""
        return ["REST", "SOAP"]


def get_protocol_adapter(service_type: str) -> BaseAdapter:
    """Raccourci fonctionnel vers ProtocolFactory.get_adapter()."""
    return ProtocolFactory.get_adapter(service_type)


__all__ = ["ProtocolFactory", "get_protocol_adapter", "HttpAdapter", "SoapAdapter"]
