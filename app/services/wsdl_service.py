"""
app/services/wsdl_service.py
============================
Service de gestion des contrats WSDL : parsing, extraction d'opérations,
association aux microservices SOAP du registre et exposition XML.
"""

from typing import Any, Optional

from lxml import etree

from app.core.exceptions import NotFoundError, ValidationError
from app.core.logging_config import get_logger
from app.db.xml_manager import XmlManager, get_xml_manager

logger = get_logger("app.services.wsdl")

WSDL_NAMESPACES = {
    "wsdl": "http://schemas.xmlsoap.org/wsdl/",
    "soap": "http://schemas.xmlsoap.org/wsdl/soap/",
}


class WsdlService:
    """Gestionnaire des descriptions WSDL des microservices SOAP."""

    def __init__(self, xml_manager: Optional[XmlManager] = None):
        self.xml_manager = xml_manager or get_xml_manager()

    def list_wsdl_documents(self) -> list[str]:
        """Liste les documents WSDL présents dans la collection 'wsdl'."""
        return self.xml_manager.list_documents("wsdl")

    def get_wsdl_document(self, document: str) -> str:
        """Restitue le contenu textuel brut d'un contrat WSDL."""
        try:
            return self.xml_manager.read_document_text(f"wsdl/{document}")
        except NotFoundError:
            raise NotFoundError(f"Contrat WSDL introuvable : {document}")

    def get_operations(self, document: str, operation_name: Optional[str] = None) -> list[dict[str, Any]]:
        """
        Extrait les opérations déclarées dans un contrat WSDL via le moteur XQuery
        (get_wsdl_operations.xq). Filtre optionnellement sur le nom de l'opération.
        """
        elements = self.xml_manager.get_wsdl_operations(document, operation_name)
        return [self.xml_manager.wsdl_operation_element_to_dict(el) for el in elements]

    def parse_wsdl(self, xml_content: str) -> etree._Element:
        """Valide et analyse un document WSDL fourni en entrée."""
        try:
            root = self.xml_manager.parse_xml(xml_content)
        except ValidationError as exc:
            raise ValidationError(f"WSDL invalide : {exc}") from exc
        if _local_name(root.tag) != "definitions":
            raise ValidationError("Le document fourni n'est pas une définition WSDL valide.")
        return root

    def save_wsdl(self, document: str, xml_content: str) -> str:
        """Enregistre ou met à jour un contrat WSDL dans la collection 'wsdl'."""
        self.parse_wsdl(xml_content)  # Validation préalable
        filename = document if document.endswith(".wsdl") else f"{document}.wsdl"
        self.xml_manager.write_document("wsdl", filename, xml_content)
        logger.info(f"Contrat WSDL enregistre : {filename}")
        return filename


def _local_name(tag: str) -> str:
    return tag.split("}", 1)[1] if tag.startswith("{") else tag


def get_wsdl_service() -> WsdlService:
    """Restitue l'instance partagée du service WSDL."""
    global _wsdl_service_instance
    try:
        return _wsdl_service_instance  # type: ignore[name-defined]
    except NameError:
        _wsdl_service_instance = WsdlService()  # type: ignore[name-defined]
        return _wsdl_service_instance  # type: ignore[name-defined]


__all__ = ["WsdlService", "get_wsdl_service", "WSDL_NAMESPACES"]
