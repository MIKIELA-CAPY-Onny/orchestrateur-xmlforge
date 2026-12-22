"""
app/services/registry_service.py
================================
Service métier pour le registre des microservices, instances, endpoints et WSDL.
"""

from typing import Any, Optional

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.core.logging_config import get_logger
from app.db.repositories.monitoring_repo import MonitoringRepository
from app.db.repositories.registry_repo import RegistryRepository
from app.db.xml_manager import XmlManager, get_xml_manager
from app.db.xmlforge_client import get_client

logger = get_logger("app.services.registry")


class RegistryService:
    """Gestionnaire métier du catalogue et du registre des services."""

    def __init__(
        self,
        registry_repo: Optional[RegistryRepository] = None,
        monitoring_repo: Optional[MonitoringRepository] = None,
        xml_manager: Optional[XmlManager] = None,
    ):
        client = get_client()
        self.registry_repo = registry_repo or RegistryRepository(client)
        self.monitoring_repo = monitoring_repo or MonitoringRepository(client)
        self.xml_manager = xml_manager or get_xml_manager()

    def register_microservice(
        self,
        provider_id: int,
        name: str,
        display_name: str,
        base_url: str,
        service_type: str = "REST",
        category_id: Optional[int] = None,
        description: Optional[str] = None,
        version: str = "1.0.0",
    ) -> int:
        """Enregistre un microservice après vérification d'unicité."""
        if self.registry_repo.get_microservice_by_name(name):
            raise ConflictError(f"Le microservice '{name}' est déjà enregistré.")

        if service_type not in ("REST", "SOAP"):
            raise ValidationError(f"Type de service invalide : {service_type}. Requis : REST ou SOAP.")

        svc_id = self.registry_repo.create_microservice(
            provider_id=provider_id,
            category_id=category_id,
            name=name,
            display_name=display_name,
            description=description,
            service_type=service_type,
            base_url=base_url.rstrip("/"),
            version=version,
            status="ACTIVE",
        )
        logger.info(f"Microservice enregistre avec succes : [ID={svc_id}] [Name={name}]")
        return svc_id

    def register_instance(
        self,
        microservice_id: int,
        instance_code: str,
        host: str,
        port: int,
        weight: int = 1,
    ) -> int:
        """Déclare une nouvelle instance réseau pour un microservice."""
        svc = self.registry_repo.get_microservice_by_id(microservice_id)
        if not svc:
            raise NotFoundError(f"Microservice ID {microservice_id} introuvable.")

        inst_id = self.registry_repo.create_instance(
            microservice_id=microservice_id,
            instance_code=instance_code,
            host=host,
            port=port,
            status="UP",
            weight=weight,
        )
        return inst_id

    def import_wsdl(self, microservice_id: int, wsdl_content: str, wsdl_url: Optional[str] = None) -> int:
        """Analyse et enregistre une description WSDL et extrait ses opérations."""
        svc = self.registry_repo.get_microservice_by_id(microservice_id)
        if not svc or svc["service_type"] != "SOAP":
            raise ValidationError(f"Le microservice ID {microservice_id} n'est pas un service SOAP.")

        root = self.xml_manager.parse_xml(wsdl_content)
        tns = root.get("targetNamespace", "http://orchestrateur.local/soap")

        service_elem = root.find("{http://schemas.xmlsoap.org/wsdl/}service")
        service_name = service_elem.get("name") if service_elem is not None else svc["name"]

        wsdl_id = self.registry_repo.create_or_update_wsdl(
            microservice_id=microservice_id,
            wsdl_url=wsdl_url,
            target_namespace=tns,
            service_name=service_name,
            raw_wsdl=wsdl_content,
        )

        # Extraction des opérations depuis le binding WSDL
        for op in root.findall(".//{http://schemas.xmlsoap.org/wsdl/}operation"):
            op_name = op.get("name")
            if op_name:
                soap_op = op.find("{http://schemas.xmlsoap.org/wsdl/soap/}operation")
                soap_action = soap_op.get("soapAction") if soap_op is not None else None
                self.registry_repo.create_wsdl_operation(
                    wsdl_id=wsdl_id,
                    operation_name=op_name,
                    soap_action=soap_action,
                )

        logger.info(f"WSDL importe avec succes pour le service ID {microservice_id}.")
        return wsdl_id


def get_registry_service() -> RegistryService:
    return RegistryService()