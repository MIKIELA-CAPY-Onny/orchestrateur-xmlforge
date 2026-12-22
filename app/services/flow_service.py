"""
app/services/flow_service.py
============================
Service métier pour la gestion et la validation des flux d'orchestration.
"""

from typing import Any, Optional

from app.core.exceptions import ConflictError, FlowValidationError, NotFoundError
from app.core.logging_config import get_logger
from app.db.repositories.flow_repo import FlowRepository
from app.db.repositories.registry_repo import RegistryRepository
from app.db.xml_manager import XmlManager, get_xml_manager
from app.db.xmlforge_client import get_client

logger = get_logger("app.services.flow")


class FlowService:
    """Gestionnaire métier des flux d'orchestration."""

    def __init__(
        self,
        flow_repo: Optional[FlowRepository] = None,
        registry_repo: Optional[RegistryRepository] = None,
        xml_manager: Optional[XmlManager] = None,
    ):
        client = get_client()
        self.flow_repo = flow_repo or FlowRepository(client)
        self.registry_repo = registry_repo or RegistryRepository(client)
        self.xml_manager = xml_manager or get_xml_manager()

    def create_flow_with_steps(
        self,
        name: str,
        display_name: str,
        created_by: int,
        steps: list[dict[str, Any]],
        description: Optional[str] = None,
        timeout_ms: int = 30000,
    ) -> int:
        """Crée un flux et l'ensemble de ses étapes ordonnées."""
        if self.flow_repo.get_flow_by_name(name):
            raise ConflictError(f"Le flux '{name}' existe déjà.")

        flow_id = self.flow_repo.create_flow(
            name=name,
            display_name=display_name,
            description=description,
            created_by=created_by,
            timeout_ms=timeout_ms,
            is_active=True,
        )

        for step in steps:
            svc_id = step["microservice_id"]
            if not self.registry_repo.get_microservice_by_id(svc_id):
                raise NotFoundError(f"Microservice ID {svc_id} introuvable pour l'étape '{step.get('step_name')}'.")

            self.flow_repo.create_step(
                flow_id=flow_id,
                step_order=step["step_order"],
                step_name=step["step_name"],
                microservice_id=svc_id,
                operation_name=step["operation_name"],
                execution_type=step.get("execution_type", "SEQUENTIAL"),
                input_mapping=step.get("input_mapping"),
                output_mapping=step.get("output_mapping"),
                condition_expr=step.get("condition_expr"),
                timeout_ms=step.get("timeout_ms", 30000),
            )

        logger.info(f"Flux d'orchestration cree : [ID={flow_id}] [Name={name}] avec {len(steps)} etapes.")
        return flow_id

    def validate_flow_execution_plan(self, flow_id: int) -> dict[str, Any]:
        """Vérifie la validité du plan d'exécution du flux."""
        flow = self.flow_repo.get_flow_by_id(flow_id)
        if not flow:
            raise NotFoundError(f"Flux ID {flow_id} introuvable.")

        steps = self.flow_repo.list_steps_with_services(flow_id)
        if not steps:
            raise FlowValidationError(f"Le flux '{flow['name']}' ne contient aucune étape.")

        errors: list[str] = []
        for s in steps:
            insts = self.registry_repo.list_instances_by_microservice(int(s["microservice_id"]))
            up_insts = [i for i in insts if i["status"] == "UP"]
            if not up_insts:
                errors.append(f"Étape '{s['step_name']}' : Aucune instance active (UP) pour '{s['service_name']}'.")

        return {
            "flow_id": flow_id,
            "flow_name": flow["name"],
            "is_valid": len(errors) == 0,
            "errors": errors,
            "steps_count": len(steps),
        }


def get_flow_service() -> FlowService:
    return FlowService()