"""
app/api/v1/registry.py
======================
Routes API pour le registre des microservices, instances, endpoints, WSDL et configurations.
"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.api.deps import (
    get_auth_repo,
    get_current_active_user,
    get_monitoring_repo,
    get_registry_repo,
    require_perm,
)
from app.core.permissions import Permission, Role
from app.db.repositories.auth_repo import AuthRepository
from app.db.repositories.monitoring_repo import MonitoringRepository
from app.db.repositories.registry_repo import RegistryRepository
from app.schemas.registry_schema import (
    ConsumerCreate,
    ConsumerRead,
    ConsumerUpdate,
    InstanceHeartbeat,
    MicroserviceCreate,
    MicroserviceDetailRead,
    MicroserviceRead,
    MicroserviceUpdate,
    ProviderCreate,
    ProviderRead,
    ProviderUpdate,
    ServiceCategoryCreate,
    ServiceCategoryRead,
    ServiceCategoryUpdate,
    ServiceConfigurationCreate,
    ServiceConfigurationRead,
    ServiceConfigurationUpdate,
    ServiceEndpointCreate,
    ServiceEndpointRead,
    ServiceEndpointUpdate,
    ServiceInstanceCreate,
    ServiceInstanceRead,
    ServiceInstanceUpdate,
    WsdlDescriptionCreate,
    WsdlDescriptionRead,
    WsdlOperationCreate,
    WsdlOperationRead,
)

router = APIRouter(prefix="/registry", tags=["Registre des Microservices"])


# ---------------------------------------------------------------------------
# Catégories de Services
# ---------------------------------------------------------------------------

@router.get("/categories", response_model=list[ServiceCategoryRead], summary="Lister les catégories")
def list_categories(
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> list[ServiceCategoryRead]:
    cats = registry_repo.list_categories()
    return [ServiceCategoryRead.model_validate(c) for c in cats]


@router.post("/categories", response_model=ServiceCategoryRead, status_code=status.HTTP_201_CREATED, summary="Créer une catégorie")
def create_category(
    payload: ServiceCategoryCreate,
    _: dict[str, Any] = Depends(require_perm(Permission.SERVICES_WRITE)),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> ServiceCategoryRead:
    cat_id = registry_repo.create_category(payload.name, payload.description)
    cat = registry_repo.get_category_by_id(cat_id)
    return ServiceCategoryRead.model_validate(cat)


@router.put("/categories/{cat_id}", response_model=ServiceCategoryRead, summary="Modifier une catégorie")
def update_category(
    cat_id: int,
    payload: ServiceCategoryUpdate,
    _: dict[str, Any] = Depends(require_perm(Permission.SERVICES_WRITE)),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> ServiceCategoryRead:
    registry_repo.update_category(cat_id, payload.name, payload.description)
    cat = registry_repo.get_category_by_id(cat_id)
    if not cat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Catégorie introuvable.")
    return ServiceCategoryRead.model_validate(cat)


@router.delete("/categories/{cat_id}", summary="Supprimer une catégorie")
def delete_category(
    cat_id: int,
    _: dict[str, Any] = Depends(require_perm(Permission.SERVICES_WRITE)),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> dict[str, str]:
    registry_repo.delete_category(cat_id)
    return {"message": f"Catégorie {cat_id} supprimée."}


# ---------------------------------------------------------------------------
# Microservices
# ---------------------------------------------------------------------------

@router.get("/services", response_model=list[MicroserviceRead], summary="Lister les microservices enregistrés")
def list_services(
    category_id: Optional[int] = Query(None),
    provider_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> list[MicroserviceRead]:
    svcs = registry_repo.list_microservices(
        category_id=category_id,
        provider_id=provider_id,
        status=status_filter,
    )
    return [MicroserviceRead.model_validate(s) for s in svcs]


@router.post("/services", response_model=MicroserviceRead, status_code=status.HTTP_201_CREATED, summary="Enregistrer un microservice")
def create_service(
    payload: MicroserviceCreate,
    request: Request,
    current_user: dict[str, Any] = Depends(require_perm(Permission.SERVICES_WRITE)),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> MicroserviceRead:
    if registry_repo.get_microservice_by_name(payload.name):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Le service '{payload.name}' existe déjà.")

    svc_id = registry_repo.create_microservice(
        provider_id=payload.provider_id,
        category_id=payload.category_id,
        name=payload.name,
        display_name=payload.display_name,
        description=payload.description,
        service_type=payload.service_type.value,
        base_url=payload.base_url,
        version=payload.version,
        status=payload.status.value,
    )

    monitoring_repo.record_audit_log(
        user_id=int(current_user["id"]),
        action="SERVICE_CREATE",
        resource_type="MICROSERVICE",
        resource_id=svc_id,
        details=f"Enregistrement du microservice '{payload.name}'.",
        ip_address=request.client.host if request.client else None,
    )

    svc = registry_repo.get_microservice_by_id(svc_id)
    return MicroserviceRead.model_validate(svc)


@router.get("/services/{service_id}", response_model=MicroserviceDetailRead, summary="Détails complets d'un microservice")
def get_service_details(
    service_id: int,
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> MicroserviceDetailRead:
    svc = registry_repo.get_microservice_by_id(service_id)
    if not svc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Microservice introuvable.")

    instances = registry_repo.list_instances_by_microservice(service_id)
    endpoints = registry_repo.list_endpoints_by_microservice(service_id)
    wsdl = registry_repo.get_wsdl_by_microservice(service_id)
    wsdl_ops = registry_repo.list_wsdl_operations(int(wsdl["id"])) if wsdl else []
    configs = registry_repo.list_configurations(service_id)

    cat = registry_repo.get_category_by_id(int(svc["category_id"])) if svc.get("category_id") else None
    prov = registry_repo.get_provider_by_id(int(svc["provider_id"]))

    detail = MicroserviceDetailRead.model_validate(svc)
    detail.category_name = cat["name"] if cat else None
    detail.provider_company = prov["company_name"] if prov else None
    detail.instances = [ServiceInstanceRead.model_validate(i) for i in instances]
    detail.endpoints = [ServiceEndpointRead.model_validate(e) for e in endpoints]
    detail.wsdl_description = WsdlDescriptionRead.model_validate(wsdl) if wsdl else None
    detail.wsdl_operations = [WsdlOperationRead.model_validate(o) for o in wsdl_ops]
    detail.configurations = [ServiceConfigurationRead.model_validate(c) for c in configs]

    return detail


@router.put("/services/{service_id}", response_model=MicroserviceRead, summary="Mettre à jour un microservice")
def update_service(
    service_id: int,
    payload: MicroserviceUpdate,
    request: Request,
    current_user: dict[str, Any] = Depends(require_perm(Permission.SERVICES_WRITE)),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> MicroserviceRead:
    svc = registry_repo.get_microservice_by_id(service_id)
    if not svc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Microservice introuvable.")

    registry_repo.update_microservice(
        service_id=service_id,
        category_id=payload.category_id,
        display_name=payload.display_name,
        description=payload.description,
        service_type=payload.service_type.value if payload.service_type else None,
        base_url=payload.base_url,
        version=payload.version,
        status=payload.status.value if payload.status else None,
    )

    monitoring_repo.record_audit_log(
        user_id=int(current_user["id"]),
        action="SERVICE_UPDATE",
        resource_type="MICROSERVICE",
        resource_id=service_id,
        details=f"Mise à jour du service ID {service_id}.",
        ip_address=request.client.host if request.client else None,
    )

    updated = registry_repo.get_microservice_by_id(service_id)
    return MicroserviceRead.model_validate(updated)


@router.delete("/services/{service_id}", summary="Supprimer un microservice")
def delete_service(
    service_id: int,
    request: Request,
    current_user: dict[str, Any] = Depends(require_perm(Permission.SERVICES_WRITE)),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> dict[str, str]:
    svc = registry_repo.get_microservice_by_id(service_id)
    if not svc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Microservice introuvable.")

    registry_repo.delete_microservice(service_id)

    monitoring_repo.record_audit_log(
        user_id=int(current_user["id"]),
        action="SERVICE_DELETE",
        resource_type="MICROSERVICE",
        resource_id=service_id,
        details=f"Suppression du service '{svc['name']}'.",
        ip_address=request.client.host if request.client else None,
    )

    return {"message": f"Microservice {service_id} supprimé avec succès."}


# ---------------------------------------------------------------------------
# Instances de Microservice
# ---------------------------------------------------------------------------

@router.get("/services/{service_id}/instances", response_model=list[ServiceInstanceRead], summary="Lister les instances d'un service")
def list_instances(
    service_id: int,
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> list[ServiceInstanceRead]:
    insts = registry_repo.list_instances_by_microservice(service_id)
    return [ServiceInstanceRead.model_validate(i) for i in insts]


@router.post("/services/{service_id}/instances", response_model=ServiceInstanceRead, status_code=status.HTTP_201_CREATED, summary="Ajouter une instance")
def create_instance(
    service_id: int,
    payload: ServiceInstanceCreate,
    _: dict[str, Any] = Depends(require_perm(Permission.INSTANCES_WRITE)),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> ServiceInstanceRead:
    inst_id = registry_repo.create_instance(
        microservice_id=service_id,
        instance_code=payload.instance_code,
        host=payload.host,
        port=payload.port,
        status=payload.status.value,
        weight=payload.weight,
    )
    inst = registry_repo.get_instance_by_id(inst_id)
    return ServiceInstanceRead.model_validate(inst)


@router.put("/instances/{instance_id}", response_model=ServiceInstanceRead, summary="Modifier une instance")
def update_instance(
    instance_id: int,
    payload: ServiceInstanceUpdate,
    _: dict[str, Any] = Depends(require_perm(Permission.INSTANCES_WRITE)),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> ServiceInstanceRead:
    registry_repo.update_instance(
        instance_id=instance_id,
        host=payload.host,
        port=payload.port,
        status=payload.status.value if payload.status else None,
        weight=payload.weight,
    )
    inst = registry_repo.get_instance_by_id(instance_id)
    if not inst:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Instance introuvable.")
    return ServiceInstanceRead.model_validate(inst)


@router.delete("/instances/{instance_id}", summary="Supprimer une instance")
def delete_instance(
    instance_id: int,
    _: dict[str, Any] = Depends(require_perm(Permission.INSTANCES_WRITE)),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> dict[str, str]:
    registry_repo.delete_instance(instance_id)
    return {"message": f"Instance {instance_id} supprimée."}


@router.post("/instances/heartbeat", summary="Rapport de santé (Heartbeat) d'une instance")
def instance_heartbeat(
    payload: InstanceHeartbeat,
    registry_repo: RegistryRepository = Depends(get_registry_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> dict[str, str]:
    registry_repo.update_instance_status(payload.instance_id, payload.status.value)
    monitoring_repo.record_health_check(
        instance_id=payload.instance_id,
        status=payload.status.value,
        response_time_ms=payload.response_time_ms,
        details=payload.details,
    )
    return {"message": "Heartbeat enregistré."}


# ---------------------------------------------------------------------------
# Endpoints REST
# ---------------------------------------------------------------------------

@router.get("/services/{service_id}/endpoints", response_model=list[ServiceEndpointRead], summary="Lister les endpoints REST")
def list_endpoints(
    service_id: int,
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> list[ServiceEndpointRead]:
    eps = registry_repo.list_endpoints_by_microservice(service_id)
    return [ServiceEndpointRead.model_validate(e) for e in eps]


@router.post("/services/{service_id}/endpoints", response_model=ServiceEndpointRead, status_code=status.HTTP_201_CREATED, summary="Ajouter un endpoint REST")
def create_endpoint(
    service_id: int,
    payload: ServiceEndpointCreate,
    _: dict[str, Any] = Depends(require_perm(Permission.ENDPOINTS_WRITE)),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> ServiceEndpointRead:
    ep_id = registry_repo.create_endpoint(
        microservice_id=service_id,
        path=payload.path,
        http_method=payload.http_method.value,
        operation_name=payload.operation_name,
        description=payload.description,
        input_format=payload.input_format,
        output_format=payload.output_format,
    )
    ep = registry_repo.get_endpoint_by_id(ep_id)
    return ServiceEndpointRead.model_validate(ep)


@router.delete("/endpoints/{endpoint_id}", summary="Supprimer un endpoint")
def delete_endpoint(
    endpoint_id: int,
    _: dict[str, Any] = Depends(require_perm(Permission.ENDPOINTS_WRITE)),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> dict[str, str]:
    registry_repo.delete_endpoint(endpoint_id)
    return {"message": f"Endpoint {endpoint_id} supprimé."}


# ---------------------------------------------------------------------------
# WSDL & Opérations SOAP
# ---------------------------------------------------------------------------

@router.get("/services/{service_id}/wsdl", response_model=Optional[WsdlDescriptionRead], summary="Obtenir le WSDL d'un service SOAP")
def get_service_wsdl(
    service_id: int,
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> Optional[WsdlDescriptionRead]:
    wsdl = registry_repo.get_wsdl_by_microservice(service_id)
    return WsdlDescriptionRead.model_validate(wsdl) if wsdl else None


@router.post("/services/{service_id}/wsdl", response_model=WsdlDescriptionRead, summary="Définir ou mettre à jour le WSDL")
def save_wsdl(
    service_id: int,
    payload: WsdlDescriptionCreate,
    _: dict[str, Any] = Depends(require_perm(Permission.WSDL_WRITE)),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> WsdlDescriptionRead:
    wsdl_id = registry_repo.create_or_update_wsdl(
        microservice_id=service_id,
        wsdl_url=payload.wsdl_url,
        target_namespace=payload.target_namespace,
        service_name=payload.service_name,
        port_name=payload.port_name,
        raw_wsdl=payload.raw_wsdl,
    )
    wsdl = registry_repo.get_wsdl_by_microservice(service_id)
    return WsdlDescriptionRead.model_validate(wsdl)


@router.get("/services/{service_id}/wsdl/operations", response_model=list[WsdlOperationRead], summary="Lister les opérations SOAP")
def list_wsdl_operations(
    service_id: int,
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> list[WsdlOperationRead]:
    wsdl = registry_repo.get_wsdl_by_microservice(service_id)
    if not wsdl:
        return []
    ops = registry_repo.list_wsdl_operations(int(wsdl["id"]))
    return [WsdlOperationRead.model_validate(o) for o in ops]


@router.post("/wsdl/{wsdl_id}/operations", response_model=WsdlOperationRead, status_code=status.HTTP_201_CREATED, summary="Déclarer une opération SOAP")
def create_wsdl_operation(
    wsdl_id: int,
    payload: WsdlOperationCreate,
    _: dict[str, Any] = Depends(require_perm(Permission.WSDL_WRITE)),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> WsdlOperationRead:
    op_id = registry_repo.create_wsdl_operation(
        wsdl_id=wsdl_id,
        operation_name=payload.operation_name,
        soap_action=payload.soap_action,
        input_message=payload.input_message,
        output_message=payload.output_message,
        input_schema=payload.input_schema,
        output_schema=payload.output_schema,
    )
    ops = registry_repo.list_wsdl_operations(wsdl_id)
    created = next((o for o in ops if int(o["id"]) == op_id), None)
    if not created:
        raise HTTPException(status_code=500, detail="Échec de création de l'opération WSDL.")
    return WsdlOperationRead.model_validate(created)


# ---------------------------------------------------------------------------
# Configurations Dynamiques
# ---------------------------------------------------------------------------

@router.get("/services/{service_id}/configurations", response_model=list[ServiceConfigurationRead], summary="Lister les configurations")
def list_configurations(
    service_id: int,
    _: dict[str, Any] = Depends(require_perm(Permission.CONFIGURATIONS_READ)),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> list[ServiceConfigurationRead]:
    cfgs = registry_repo.list_configurations(service_id)
    return [ServiceConfigurationRead.model_validate(c) for c in cfgs]


@router.post("/services/{service_id}/configurations", response_model=ServiceConfigurationRead, summary="Définir une clé de configuration")
def set_configuration(
    service_id: int,
    payload: ServiceConfigurationCreate,
    _: dict[str, Any] = Depends(require_perm(Permission.CONFIGURATIONS_WRITE)),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> ServiceConfigurationRead:
    registry_repo.set_configuration(
        microservice_id=service_id,
        config_key=payload.config_key,
        config_value=payload.config_value,
        is_encrypted=payload.is_encrypted,
    )
    cfg = registry_repo.get_configuration(service_id, payload.config_key)
    return ServiceConfigurationRead.model_validate(cfg)