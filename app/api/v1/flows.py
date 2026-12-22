"""
app/api/v1/flows.py
===================
Routes API pour la gestion des flux d'orchestration, de leurs étapes,
de la validation syntaxique et sémantique, et de l'import/export XML.
"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.api.deps import (
    get_auth_repo,
    get_current_active_user,
    get_flow_repo,
    get_monitoring_repo,
    get_registry_repo,
    get_xml_mgmt,
    require_perm,
)
from app.core.permissions import Permission
from app.db.repositories.auth_repo import AuthRepository
from app.db.repositories.flow_repo import FlowRepository
from app.db.repositories.monitoring_repo import MonitoringRepository
from app.db.repositories.registry_repo import RegistryRepository
from app.db.xml_manager import XmlManager
from app.schemas.flow_schema import (
    FlowExportXmlResponse,
    FlowImportXmlRequest,
    FlowStepCreate,
    FlowStepRead,
    FlowStepUpdate,
    FlowStepWithServiceRead,
    FlowValidationResult,
    OrchestrationFlowCreate,
    OrchestrationFlowDetailRead,
    OrchestrationFlowRead,
    OrchestrationFlowUpdate,
)

router = APIRouter(prefix="/flows", tags=["Flux d'Orchestration"])


@router.get("", response_model=list[OrchestrationFlowRead], summary="Lister les flux d'orchestration")
def list_flows(
    active_only: bool = Query(False),
    flow_repo: FlowRepository = Depends(get_flow_repo),
) -> list[OrchestrationFlowRead]:
    flows = flow_repo.list_flows(is_active=True if active_only else None)
    return [OrchestrationFlowRead.model_validate(f) for f in flows]


@router.post("", response_model=OrchestrationFlowDetailRead, status_code=status.HTTP_201_CREATED, summary="Créer un flux d'orchestration avec ses étapes")
def create_flow(
    payload: OrchestrationFlowCreate,
    request: Request,
    current_user: dict[str, Any] = Depends(require_perm(Permission.FLOWS_WRITE)),
    flow_repo: FlowRepository = Depends(get_flow_repo),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> OrchestrationFlowDetailRead:
    if flow_repo.get_flow_by_name(payload.name):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Un flux nommé '{payload.name}' existe déjà.",
        )

    # Vérification de l'existence des microservices référencés dans les étapes
    for step in payload.steps:
        if not registry_repo.get_microservice_by_id(step.microservice_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Microservice ID {step.microservice_id} introuvable pour l'étape '{step.step_name}'.",
            )

    flow_id = flow_repo.create_flow(
        name=payload.name,
        display_name=payload.display_name,
        description=payload.description,
        created_by=int(current_user["id"]),
        timeout_ms=payload.timeout_ms,
        is_active=payload.is_active,
    )

    # Création ordonnée des étapes
    for step in payload.steps:
        flow_repo.create_step(
            flow_id=flow_id,
            step_order=step.step_order,
            step_name=step.step_name,
            microservice_id=step.microservice_id,
            operation_name=step.operation_name,
            execution_type=step.execution_type.value,
            input_mapping=step.input_mapping,
            output_mapping=step.output_mapping,
            condition_expr=step.condition_expr,
            timeout_ms=step.timeout_ms,
        )

    monitoring_repo.record_audit_log(
        user_id=int(current_user["id"]),
        action="FLOW_CREATE",
        resource_type="ORCHESTRATION_FLOW",
        resource_id=flow_id,
        details=f"Création du flux '{payload.name}' avec {len(payload.steps)} étapes.",
        ip_address=request.client.host if request.client else None,
    )

    return get_flow_details(flow_id, flow_repo, None)


@router.get("/{flow_id}", response_model=OrchestrationFlowDetailRead, summary="Détails complets d'un flux et de ses étapes")
def get_flow_details(
    flow_id: int,
    flow_repo: FlowRepository = Depends(get_flow_repo),
    auth_repo: Optional[AuthRepository] = Depends(get_auth_repo),
) -> OrchestrationFlowDetailRead:
    flow = flow_repo.get_flow_by_id(flow_id)
    if not flow:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flux d'orchestration introuvable.")

    steps = flow_repo.list_steps_with_services(flow_id)
    creator_name = None
    if auth_repo and flow.get("created_by"):
        user = auth_repo.get_user_by_id(int(flow["created_by"]))
        creator_name = user["full_name"] if user else None

    detail = OrchestrationFlowDetailRead.model_validate(flow)
    detail.creator_username = creator_name
    detail.steps = [
        FlowStepWithServiceRead(
            id=int(s["id"]),
            flow_id=int(s["flow_id"]),
            step_order=int(s["step_order"]),
            step_name=s["step_name"],
            microservice_id=int(s["microservice_id"]),
            operation_name=s["operation_name"],
            execution_type=s["execution_type"],
            input_mapping=s.get("input_mapping"),
            output_mapping=s.get("output_mapping"),
            condition_expr=s.get("condition_expr"),
            timeout_ms=int(s.get("timeout_ms", 30000)),
            created_at=s.get("created_at"),
            service_name=s["service_name"],
            service_type=s["service_type"],
            base_url=s["base_url"],
        )
        for s in steps
    ]

    return detail


@router.put("/{flow_id}", response_model=OrchestrationFlowRead, summary="Mettre à jour les métadonnées d'un flux")
def update_flow(
    flow_id: int,
    payload: OrchestrationFlowUpdate,
    request: Request,
    current_user: dict[str, Any] = Depends(require_perm(Permission.FLOWS_WRITE)),
    flow_repo: FlowRepository = Depends(get_flow_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> OrchestrationFlowRead:
    flow = flow_repo.get_flow_by_id(flow_id)
    if not flow:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flux d'orchestration introuvable.")

    flow_repo.update_flow(
        flow_id=flow_id,
        display_name=payload.display_name,
        description=payload.description,
        timeout_ms=payload.timeout_ms,
        is_active=payload.is_active,
    )

    monitoring_repo.record_audit_log(
        user_id=int(current_user["id"]),
        action="FLOW_UPDATE",
        resource_type="ORCHESTRATION_FLOW",
        resource_id=flow_id,
        details=f"Mise à jour du flux ID {flow_id}.",
        ip_address=request.client.host if request.client else None,
    )

    updated = flow_repo.get_flow_by_id(flow_id)
    return OrchestrationFlowRead.model_validate(updated)


@router.delete("/{flow_id}", summary="Supprimer un flux d'orchestration")
def delete_flow(
    flow_id: int,
    request: Request,
    current_user: dict[str, Any] = Depends(require_perm(Permission.FLOWS_WRITE)),
    flow_repo: FlowRepository = Depends(get_flow_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> dict[str, str]:
    flow = flow_repo.get_flow_by_id(flow_id)
    if not flow:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flux d'orchestration introuvable.")

    flow_repo.delete_flow(flow_id)

    monitoring_repo.record_audit_log(
        user_id=int(current_user["id"]),
        action="FLOW_DELETE",
        resource_type="ORCHESTRATION_FLOW",
        resource_id=flow_id,
        details=f"Suppression du flux '{flow['name']}'.",
        ip_address=request.client.host if request.client else None,
    )

    return {"message": f"Flux {flow_id} supprimé avec succès."}


# ---------------------------------------------------------------------------
# Étapes de Flux
# ---------------------------------------------------------------------------

@router.post("/{flow_id}/steps", response_model=FlowStepRead, status_code=status.HTTP_201_CREATED, summary="Ajouter une étape au flux")
def add_step_to_flow(
    flow_id: int,
    payload: FlowStepCreate,
    _: dict[str, Any] = Depends(require_perm(Permission.FLOWS_WRITE)),
    flow_repo: FlowRepository = Depends(get_flow_repo),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> FlowStepRead:
    if not flow_repo.get_flow_by_id(flow_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flux introuvable.")
    if not registry_repo.get_microservice_by_id(payload.microservice_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Microservice introuvable.")

    step_id = flow_repo.create_step(
        flow_id=flow_id,
        step_order=payload.step_order,
        step_name=payload.step_name,
        microservice_id=payload.microservice_id,
        operation_name=payload.operation_name,
        execution_type=payload.execution_type.value,
        input_mapping=payload.input_mapping,
        output_mapping=payload.output_mapping,
        condition_expr=payload.condition_expr,
        timeout_ms=payload.timeout_ms,
    )
    step = flow_repo.get_step_by_id(step_id)
    return FlowStepRead.model_validate(step)


@router.delete("/{flow_id}/steps/{step_id}", summary="Supprimer une étape")
def delete_step(
    flow_id: int,
    step_id: int,
    _: dict[str, Any] = Depends(require_perm(Permission.FLOWS_WRITE)),
    flow_repo: FlowRepository = Depends(get_flow_repo),
) -> dict[str, str]:
    flow_repo.delete_step(step_id)
    return {"message": f"Étape {step_id} supprimée."}


# ---------------------------------------------------------------------------
# Validation & Import/Export XML
# ---------------------------------------------------------------------------

@router.get("/{flow_id}/validate", response_model=FlowValidationResult, summary="Valider le plan d'exécution du flux")
def validate_flow(
    flow_id: int,
    flow_repo: FlowRepository = Depends(get_flow_repo),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> FlowValidationResult:
    flow = flow_repo.get_flow_by_id(flow_id)
    if not flow:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flux introuvable.")

    steps = flow_repo.list_steps_with_services(flow_id)
    errors: list[str] = []
    warnings: list[str] = []
    plan: list[dict[str, Any]] = []

    if not steps:
        errors.append("Le flux ne comporte aucune étape déclarée.")

    for s in steps:
        svc = registry_repo.get_microservice_by_id(int(s["microservice_id"]))
        if not svc:
            errors.append(f"Étape '{s['step_name']}' : Microservice ID {s['microservice_id']} introuvable.")
        elif svc["status"] != "ACTIVE":
            warnings.append(f"Étape '{s['step_name']}' : Le microservice '{svc['name']}' n'est pas actif (Statut: {svc['status']}).")

        insts = registry_repo.list_instances_by_microservice(int(s["microservice_id"]))
        active_insts = [i for i in insts if i["status"] == "UP"]
        if not active_insts:
            warnings.append(f"Étape '{s['step_name']}' : Aucune instance active (UP) pour le service '{s['service_name']}'.")

        plan.append({
            "step_order": s["step_order"],
            "step_name": s["step_name"],
            "service_name": s["service_name"],
            "service_type": s["service_type"],
            "operation": s["operation_name"],
            "execution_type": s["execution_type"],
            "timeout_ms": s["timeout_ms"],
        })

    return FlowValidationResult(
        is_valid=len(errors) == 0,
        flow_name=flow["name"],
        errors=errors,
        warnings=warnings,
        step_count=len(steps),
        execution_plan=plan,
    )


@router.get("/{flow_id}/export-xml", response_model=FlowExportXmlResponse, summary="Exporter la définition du flux en XML")
def export_flow_xml(
    flow_id: int,
    flow_repo: FlowRepository = Depends(get_flow_repo),
) -> FlowExportXmlResponse:
    flow = flow_repo.get_flow_by_id(flow_id)
    if not flow:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flux introuvable.")

    steps = flow_repo.list_steps_with_services(flow_id)

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<flow id="{flow["name"]}" timeoutMs="{flow["timeout_ms"]}" active="{str(bool(flow["is_active"])).lower()}">',
        f'  <displayName>{flow["display_name"]}</displayName>',
        f'  <description>{flow.get("description") or ""}</description>',
        '  <steps>',
    ]

    for s in steps:
        lines.append(f'    <step order="{s["step_order"]}" name="{s["step_name"]}" service="{s["service_name"]}" '
                     f'operation="{s["operation_name"]}" type="{s["execution_type"]}" timeoutMs="{s["timeout_ms"]}">')
        if s.get("input_mapping"):
            lines.append(f'      <inputMapping>{s["input_mapping"]}</inputMapping>')
        if s.get("output_mapping"):
            lines.append(f'      <outputMapping>{s["output_mapping"]}</outputMapping>')
        lines.append('    </step>')

    lines.append('  </steps>')
    lines.append('</flow>')

    return FlowExportXmlResponse(
        flow_id=flow_id,
        flow_name=flow["name"],
        xml_content="\n".join(lines),
    )


@router.post("/import-xml", response_model=OrchestrationFlowDetailRead, status_code=status.HTTP_201_CREATED, summary="Importer un flux depuis un document XML")
def import_flow_xml(
    payload: FlowImportXmlRequest,
    current_user: dict[str, Any] = Depends(require_perm(Permission.FLOWS_WRITE)),
    flow_repo: FlowRepository = Depends(get_flow_repo),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
    xml_mgmt: XmlManager = Depends(get_xml_mgmt),
) -> OrchestrationFlowDetailRead:
    root = xml_mgmt.parse_xml(payload.xml_content)
    flow_name = root.get("id")
    if not flow_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Attribut 'id' manquant sur la balise racine <flow>.")

    display_name_elem = root.find("displayName")
    display_name = display_name_elem.text if display_name_elem is not None else flow_name
    desc_elem = root.find("description")
    description = desc_elem.text if desc_elem is not None else None
    timeout_ms = int(root.get("timeoutMs", 30000))

    if flow_repo.get_flow_by_name(flow_name):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Le flux '{flow_name}' existe déjà.")

    flow_id = flow_repo.create_flow(
        name=flow_name,
        display_name=display_name,
        description=description,
        created_by=int(current_user["id"]),
        timeout_ms=timeout_ms,
        is_active=True,
    )

    steps_elem = root.find("steps")
    if steps_elem is not None:
        for step_elem in steps_elem.findall("step"):
            order = int(step_elem.get("order", 1))
            name = step_elem.get("name", f"step_{order}")
            svc_name = step_elem.get("service")
            op_name = step_elem.get("operation")
            exec_type = step_elem.get("type", "SEQUENTIAL").upper()
            step_timeout = int(step_elem.get("timeoutMs", 30000))

            svc = registry_repo.get_microservice_by_name(svc_name)
            if not svc:
                flow_repo.delete_flow(flow_id)
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Service '{svc_name}' introuvable.")

            in_map = step_elem.find("inputMapping")
            out_map = step_elem.find("outputMapping")

            flow_repo.create_step(
                flow_id=flow_id,
                step_order=order,
                step_name=name,
                microservice_id=int(svc["id"]),
                operation_name=op_name,
                execution_type=exec_type,
                input_mapping=in_map.text if in_map is not None else None,
                output_mapping=out_map.text if out_map is not None else None,
                timeout_ms=step_timeout,
            )

    return get_flow_details(flow_id, flow_repo, None)