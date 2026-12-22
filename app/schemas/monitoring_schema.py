"""
app/schemas/monitoring_schema.py
================================
Modèles Pydantic v2 pour les contrôles de santé, événements de surveillance,
journaux d'exécution, erreurs et traces d'audit.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class HealthStatusEnum(str, Enum):
    UP = "UP"
    DOWN = "DOWN"
    DEGRADED = "DEGRADED"
    UNKNOWN = "UNKNOWN"


class EventSeverityEnum(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class LogLevelEnum(str, Enum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


# ---------------------------------------------------------------------------
# Contrôles de Santé (Health Checks)
# ---------------------------------------------------------------------------

class HealthCheckCreate(BaseModel):
    instance_id: int = Field(..., ge=1)
    status: HealthStatusEnum = Field(HealthStatusEnum.UP)
    response_time_ms: Optional[int] = Field(None, ge=0)
    details: Optional[str] = Field(None, max_length=500)

    model_config = ConfigDict(from_attributes=True)


class HealthCheckRead(BaseModel):
    id: int
    instance_id: int
    status: HealthStatusEnum
    response_time_ms: Optional[int] = None
    details: Optional[str] = None
    checked_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class SystemHealthSummary(BaseModel):
    status: HealthStatusEnum
    database_connected: bool
    database_latency_ms: float
    services_total: int
    instances_total: int
    instances_up: int
    instances_down: int
    timestamp: datetime


# ---------------------------------------------------------------------------
# Événements de Supervision (Monitoring Events)
# ---------------------------------------------------------------------------

class MonitoringEventCreate(BaseModel):
    microservice_id: Optional[int] = Field(None, ge=1)
    event_type: str = Field(..., min_length=2, max_length=100)
    severity: EventSeverityEnum = Field(EventSeverityEnum.INFO)
    message: str = Field(..., min_length=1)
    metadata_payload: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class MonitoringEventRead(BaseModel):
    id: int
    microservice_id: Optional[int] = None
    event_type: str
    severity: EventSeverityEnum
    message: str
    metadata_payload: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Journaux d'Exécution & Erreurs
# ---------------------------------------------------------------------------

class ExecutionLogCreate(BaseModel):
    request_id: int = Field(..., ge=1)
    step_id: Optional[int] = Field(None, ge=1)
    log_level: LogLevelEnum = Field(LogLevelEnum.INFO)
    message: str = Field(..., min_length=1)
    details: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ExecutionLogRead(BaseModel):
    id: int
    request_id: int
    step_id: Optional[int] = None
    log_level: LogLevelEnum
    message: str
    details: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class ErrorLogCreate(BaseModel):
    request_id: Optional[int] = Field(None, ge=1)
    error_code: str = Field(..., min_length=2, max_length=100)
    error_message: str = Field(..., min_length=1)
    stack_trace: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ErrorLogRead(BaseModel):
    id: int
    request_id: Optional[int] = None
    error_code: str
    error_message: str
    stack_trace: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Traces d'Audit (Audit Logs)
# ---------------------------------------------------------------------------

class AuditLogCreate(BaseModel):
    user_id: Optional[int] = Field(None, ge=1)
    action: str = Field(..., min_length=2, max_length=100)
    resource_type: str = Field(..., min_length=2, max_length=100)
    resource_id: Optional[int] = None
    details: Optional[str] = None
    ip_address: Optional[str] = Field(None, max_length=50)

    model_config = ConfigDict(from_attributes=True)


class AuditLogRead(BaseModel):
    id: int
    user_id: Optional[int] = None
    action: str
    resource_type: str
    resource_id: Optional[int] = None
    details: Optional[str] = None
    ip_address: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Statistiques de la Plateforme (Dashboard)
# ---------------------------------------------------------------------------

class PlatformStatistics(BaseModel):
    total_services: int = 0
    total_instances: int = 0
    instances_up: int = 0
    total_flows: int = 0
    total_executions: int = 0
    executions_success: int = 0
    executions_failed: int = 0
    success_rate_pct: float = 0.0
    avg_latency_ms: float = 0.0