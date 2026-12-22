"""
app/api/v1/monitoring.py
========================
Routes API pour la surveillance opérationnelle, les vérifications de santé (Health Check),
les métriques du tableau de bord, les événements et les traces d'audit.
"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import (
    get_current_active_user,
    get_db_client,
    get_monitoring_repo,
    require_perm,
)
from app.core.permissions import Permission
from app.core.security import utcnow
from app.db.repositories.monitoring_repo import MonitoringRepository
from app.db.xmlforge_client import XmlForgeClient
from app.schemas.monitoring_schema import (
    AuditLogRead,
    ErrorLogRead,
    EventSeverityEnum,
    ExecutionLogRead,
    HealthCheckRead,
    HealthStatusEnum,
    LogLevelEnum,
    MonitoringEventCreate,
    MonitoringEventRead,
    PlatformStatistics,
    SystemHealthSummary,
)

router = APIRouter(prefix="/monitoring", tags=["Supervision & Audit"])


@router.get("/health", response_model=SystemHealthSummary, summary="Contrôle de santé global du système")
def get_system_health(
    client: XmlForgeClient = Depends(get_db_client),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> SystemHealthSummary:
    """Vérifie la connectivité et la latence TCP vers XMLForge et l'état des instances réseau."""
    db_health = client.check_health()
    stats = monitoring_repo.get_platform_stats()

    is_healthy = db_health["connected"] and (stats["instances_down"] == 0 or stats["instances_up"] > 0)
    system_status = HealthStatusEnum.UP if is_healthy else HealthStatusEnum.DEGRADED

    return SystemHealthSummary(
        status=system_status,
        database_connected=db_health["connected"],
        database_latency_ms=db_health["latency_ms"],
        services_total=stats["total_services"],
        instances_total=stats["total_instances"],
        instances_up=stats["instances_up"],
        instances_down=stats["instances_down"],
        timestamp=utcnow(),
    )


@router.get("/statistics", response_model=PlatformStatistics, summary="Statistiques agrégées pour le tableau de bord")
def get_platform_statistics(
    _: dict[str, Any] = Depends(require_perm(Permission.MONITORING_READ)),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> PlatformStatistics:
    stats = monitoring_repo.get_platform_stats()
    return PlatformStatistics(
        total_services=stats.get("total_services", 0),
        total_instances=stats.get("total_instances", 0),
        instances_up=stats.get("instances_up", 0),
        total_flows=stats.get("total_flows", 0),
        total_executions=stats.get("total_executions", 0),
        executions_success=stats.get("executions_success", 0),
        executions_failed=stats.get("executions_failed", 0),
        success_rate_pct=stats.get("success_rate_pct", 0.0),
        avg_latency_ms=stats.get("avg_latency_ms", 0.0),
    )


@router.get("/events", response_model=list[MonitoringEventRead], summary="Consulter les événements de supervision")
def list_monitoring_events(
    microservice_id: Optional[int] = Query(None),
    severity: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    _: dict[str, Any] = Depends(require_perm(Permission.MONITORING_READ)),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> list[MonitoringEventRead]:
    events = monitoring_repo.list_monitoring_events(
        microservice_id=microservice_id,
        severity=severity,
        limit=limit,
    )
    return [MonitoringEventRead.model_validate(e) for e in events]


@router.post("/events", response_model=MonitoringEventRead, status_code=status.HTTP_201_CREATED, summary="Enregistrer un événement de surveillance")
def create_monitoring_event(
    payload: MonitoringEventCreate,
    _: dict[str, Any] = Depends(require_perm(Permission.MONITORING_READ)),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> MonitoringEventRead:
    event_id = monitoring_repo.record_monitoring_event(
        microservice_id=payload.microservice_id,
        event_type=payload.event_type,
        severity=payload.severity.value,
        message=payload.message,
        metadata_payload=payload.metadata_payload,
    )
    events = monitoring_repo.list_monitoring_events(limit=1)
    if not events:
        raise HTTPException(status_code=500, detail="Échec d'enregistrement de l'événement.")
    return MonitoringEventRead.model_validate(events[0])


@router.get("/logs", response_model=list[ExecutionLogRead], summary="Rechercher dans les journaux d'exécution")
def list_execution_logs(
    request_id: Optional[int] = Query(None),
    log_level: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    _: dict[str, Any] = Depends(require_perm(Permission.LOGS_READ)),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> list[ExecutionLogRead]:
    logs = monitoring_repo.list_execution_logs(
        request_id=request_id,
        log_level=log_level,
        limit=limit,
    )
    return [ExecutionLogRead.model_validate(l) for l in logs]


@router.get("/errors", response_model=list[ErrorLogRead], summary="Consulter les journaux d'erreurs")
def list_error_logs(
    request_id: Optional[int] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    _: dict[str, Any] = Depends(require_perm(Permission.ERRORS_READ)),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> list[ErrorLogRead]:
    errors = monitoring_repo.list_error_logs(
        request_id=request_id,
        limit=limit,
    )
    return [ErrorLogRead.model_validate(e) for e in errors]


@router.get("/audit", response_model=list[AuditLogRead], summary="Consulter le journal d'audit de sécurité")
def list_audit_logs(
    user_id: Optional[int] = Query(None),
    action: Optional[str] = Query(None),
    resource_type: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    _: dict[str, Any] = Depends(require_perm(Permission.AUDIT_READ)),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> list[AuditLogRead]:
    audits = monitoring_repo.list_audit_logs(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        limit=limit,
    )
    return [AuditLogRead.model_validate(a) for a in audits]