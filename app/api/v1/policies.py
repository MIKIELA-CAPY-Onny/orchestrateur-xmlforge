"""
app/api/v1/policies.py
======================
Routes API pour les politiques de Load Balancing, de Réessai (Retry) et de Routage dynamique.
"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import (
    get_current_active_user,
    get_monitoring_repo,
    get_policy_repo,
    get_registry_repo,
    require_perm,
)
from app.core.permissions import Permission
from app.db.repositories.monitoring_repo import MonitoringRepository
from app.db.repositories.policy_repo import PolicyRepository
from app.db.repositories.registry_repo import RegistryRepository
from app.schemas.policy_schema import (
    LoadBalancingPolicyCreate,
    LoadBalancingPolicyRead,
    LoadBalancingPolicyUpdate,
    RetryPolicyCreate,
    RetryPolicyRead,
    RetryPolicyUpdate,
    RoutingRuleCreate,
    RoutingRuleRead,
    RoutingRuleUpdate,
    ServicePoliciesRead,
)

router = APIRouter(prefix="/policies", tags=["Politiques & Routage"])


# ---------------------------------------------------------------------------
# Vue Consolidée des Politiques d'un Service
# ---------------------------------------------------------------------------

@router.get("/services/{service_id}", response_model=ServicePoliciesRead, summary="Consulter l'ensemble des politiques d'un service")
def get_service_policies(
    service_id: int,
    registry_repo: RegistryRepository = Depends(get_registry_repo),
    policy_repo: PolicyRepository = Depends(get_policy_repo),
) -> ServicePoliciesRead:
    svc = registry_repo.get_microservice_by_id(service_id)
    if not svc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Microservice introuvable.")

    lb = policy_repo.get_active_lb_policy(service_id)
    retry = policy_repo.get_active_retry_policy(service_id)
    routes = policy_repo.list_routing_rules(service_id)

    return ServicePoliciesRead(
        microservice_id=service_id,
        microservice_name=svc["name"],
        load_balancing=LoadBalancingPolicyRead.model_validate(lb) if lb else None,
        retry_policy=RetryPolicyRead.model_validate(retry) if retry else None,
        routing_rules=[RoutingRuleRead.model_validate(r) for r in routes],
    )


# ---------------------------------------------------------------------------
# Politiques de Load Balancing
# ---------------------------------------------------------------------------

@router.get("/load-balancing/{service_id}", response_model=Optional[LoadBalancingPolicyRead], summary="Politique LB active d'un service")
def get_lb_policy(
    service_id: int,
    policy_repo: PolicyRepository = Depends(get_policy_repo),
) -> Optional[LoadBalancingPolicyRead]:
    lb = policy_repo.get_active_lb_policy(service_id)
    return LoadBalancingPolicyRead.model_validate(lb) if lb else None


@router.post("/load-balancing", response_model=LoadBalancingPolicyRead, status_code=status.HTTP_201_CREATED, summary="Définir une politique de Load Balancing")
def create_lb_policy(
    payload: LoadBalancingPolicyCreate,
    request: Request,
    current_user: dict[str, Any] = Depends(require_perm(Permission.POLICIES_WRITE)),
    policy_repo: PolicyRepository = Depends(get_policy_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> LoadBalancingPolicyRead:
    lb_id = policy_repo.create_lb_policy(
        microservice_id=payload.microservice_id,
        policy_type=payload.policy_type.value,
        is_active=payload.is_active,
    )

    monitoring_repo.record_audit_log(
        user_id=int(current_user["id"]),
        action="POLICY_LB_SET",
        resource_type="LOAD_BALANCING_POLICY",
        resource_id=lb_id,
        details=f"Politique LB '{payload.policy_type.value}' appliquée au service {payload.microservice_id}.",
        ip_address=request.client.host if request.client else None,
    )

    lb = policy_repo.get_active_lb_policy(payload.microservice_id)
    if not lb:
        raise HTTPException(status_code=500, detail="Échec de récupération de la politique LB.")
    return LoadBalancingPolicyRead.model_validate(lb)


# ---------------------------------------------------------------------------
# Politiques de Réessai (Retry)
# ---------------------------------------------------------------------------

@router.get("/retry/{service_id}", response_model=Optional[RetryPolicyRead], summary="Politique Retry active d'un service")
def get_retry_policy(
    service_id: int,
    policy_repo: PolicyRepository = Depends(get_policy_repo),
) -> Optional[RetryPolicyRead]:
    retry = policy_repo.get_active_retry_policy(service_id)
    return RetryPolicyRead.model_validate(retry) if retry else None


@router.post("/retry", response_model=RetryPolicyRead, status_code=status.HTTP_201_CREATED, summary="Définir une politique de Retry")
def create_retry_policy(
    payload: RetryPolicyCreate,
    request: Request,
    current_user: dict[str, Any] = Depends(require_perm(Permission.POLICIES_WRITE)),
    policy_repo: PolicyRepository = Depends(get_policy_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> RetryPolicyRead:
    retry_id = policy_repo.create_retry_policy(
        microservice_id=payload.microservice_id,
        max_attempts=payload.max_attempts,
        delay_ms=payload.delay_ms,
        backoff_factor=payload.backoff_factor,
        is_active=payload.is_active,
    )

    monitoring_repo.record_audit_log(
        user_id=int(current_user["id"]),
        action="POLICY_RETRY_SET",
        resource_type="RETRY_POLICY",
        resource_id=retry_id,
        details=f"Politique Retry ({payload.max_attempts}x / {payload.delay_ms}ms) appliquée au service {payload.microservice_id}.",
        ip_address=request.client.host if request.client else None,
    )

    retry = policy_repo.get_active_retry_policy(payload.microservice_id)
    if not retry:
        raise HTTPException(status_code=500, detail="Échec de récupération de la politique Retry.")
    return RetryPolicyRead.model_validate(retry)


# ---------------------------------------------------------------------------
# Règles de Routage
# ---------------------------------------------------------------------------

@router.get("/routing/{service_id}", response_model=list[RoutingRuleRead], summary="Lister les règles de routage d'un service")
def list_routing_rules(
    service_id: int,
    policy_repo: PolicyRepository = Depends(get_policy_repo),
) -> list[RoutingRuleRead]:
    rules = policy_repo.list_routing_rules(service_id)
    return [RoutingRuleRead.model_validate(r) for r in rules]


@router.post("/routing", response_model=RoutingRuleRead, status_code=status.HTTP_201_CREATED, summary="Créer une règle de routage dynamique")
def create_routing_rule(
    payload: RoutingRuleCreate,
    request: Request,
    current_user: dict[str, Any] = Depends(require_perm(Permission.POLICIES_WRITE)),
    policy_repo: PolicyRepository = Depends(get_policy_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> RoutingRuleRead:
    rule_id = policy_repo.create_routing_rule(
        microservice_id=payload.microservice_id,
        rule_name=payload.rule_name,
        condition_expr=payload.condition_expr,
        target_microservice_id=payload.target_microservice_id,
        priority=payload.priority,
        is_active=payload.is_active,
    )

    monitoring_repo.record_audit_log(
        user_id=int(current_user["id"]),
        action="ROUTING_RULE_CREATE",
        resource_type="ROUTING_RULE",
        resource_id=rule_id,
        details=f"Règle de routage '{payload.rule_name}' créée (Source: {payload.microservice_id} -> Cible: {payload.target_microservice_id}).",
        ip_address=request.client.host if request.client else None,
    )

    rule = policy_repo.get_routing_rule_by_id(rule_id)
    if not rule:
        raise HTTPException(status_code=500, detail="Échec de création de la règle de routage.")
    return RoutingRuleRead.model_validate(rule)


@router.delete("/routing/{rule_id}", summary="Supprimer une règle de routage")
def delete_routing_rule(
    rule_id: int,
    request: Request,
    current_user: dict[str, Any] = Depends(require_perm(Permission.POLICIES_WRITE)),
    policy_repo: PolicyRepository = Depends(get_policy_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> dict[str, str]:
    rule = policy_repo.get_routing_rule_by_id(rule_id)
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Règle de routage introuvable.")

    policy_repo.delete_routing_rule(rule_id)

    monitoring_repo.record_audit_log(
        user_id=int(current_user["id"]),
        action="ROUTING_RULE_DELETE",
        resource_type="ROUTING_RULE",
        resource_id=rule_id,
        details=f"Suppression de la règle de routage '{rule['rule_name']}'.",
        ip_address=request.client.host if request.client else None,
    )

    return {"message": f"Règle de routage {rule_id} supprimée."}