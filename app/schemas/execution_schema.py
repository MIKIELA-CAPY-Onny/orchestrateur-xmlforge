"""
app/schemas/execution_schema.py
===============================
Modèles Pydantic v2 pour les requêtes de consommation, l'exécution des flux,
les traces d'étapes et les réponses agrégées.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Optional, Union

from pydantic import BaseModel, ConfigDict, Field


class RequestStatusEnum(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    TIMEOUT = "TIMEOUT"


class StepExecutionStatusEnum(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    TIMEOUT = "TIMEOUT"
    SKIPPED = "SKIPPED"


# ---------------------------------------------------------------------------
# Déclenchement d'un Flux
# ---------------------------------------------------------------------------

class FlowExecutionTriggerRequest(BaseModel):
    flow_id: Optional[int] = Field(None, ge=1, description="Identifiant numérique du flux")
    flow_code: Optional[str] = Field(None, min_length=2, max_length=150, description="Nom/code du flux (ex: flow-demo-sequentielle)")
    input_payload: Union[dict[str, Any], list[Any], str] = Field(
        default_factory=dict,
        description="Données d'entrée fournies au flux (JSON, dict ou chaîne XML)"
    )
    timeout_override_ms: Optional[int] = Field(None, ge=500, le=600000, description="Surcharge optionnelle du timeout global")
    async_mode: bool = Field(False, description="Exécution asynchrone sans bloquer l'appelant")

    model_config = ConfigDict(str_strip_whitespace=True)


# ---------------------------------------------------------------------------
# Requêtes Consommateurs (consumer_requests)
# ---------------------------------------------------------------------------

class ConsumerRequestCreate(BaseModel):
    consumer_id: int = Field(..., ge=1)
    flow_id: int = Field(..., ge=1)
    request_payload: Optional[str] = None
    status: RequestStatusEnum = Field(RequestStatusEnum.PENDING)

    model_config = ConfigDict(from_attributes=True)


class ConsumerRequestRead(BaseModel):
    id: int
    consumer_id: int
    flow_id: int
    request_payload: Optional[str] = None
    response_payload: Optional[str] = None
    http_status_code: Optional[int] = None
    status: RequestStatusEnum
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Exécution des Étapes (request_executions)
# ---------------------------------------------------------------------------

class RequestExecutionCreate(BaseModel):
    request_id: int = Field(..., ge=1)
    step_id: int = Field(..., ge=1)
    instance_id: Optional[int] = Field(None, ge=1)
    status: StepExecutionStatusEnum = Field(StepExecutionStatusEnum.PENDING)
    attempt_count: int = Field(1, ge=1)
    input_payload: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class RequestExecutionRead(BaseModel):
    id: int
    request_id: int
    step_id: int
    instance_id: Optional[int] = None
    status: StepExecutionStatusEnum
    attempt_count: int
    input_payload: Optional[str] = None
    output_payload: Optional[str] = None
    duration_ms: Optional[int] = None
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class RequestExecutionWithStepRead(RequestExecutionRead):
    step_order: int
    step_name: str
    service_name: str
    instance_code: Optional[str] = None


# ---------------------------------------------------------------------------
# Résultat Restitué au Client
# ---------------------------------------------------------------------------

class StepExecutionSummary(BaseModel):
    step_order: int
    step_name: str
    service_name: str
    status: StepExecutionStatusEnum
    attempt_count: int
    duration_ms: Optional[int] = None
    output_payload: Optional[Any] = None
    error_message: Optional[str] = None


class FlowExecutionResponse(BaseModel):
    request_id: int
    flow_id: int
    flow_name: str
    status: RequestStatusEnum
    http_status_code: int = 200
    duration_ms: int = 0
    output_payload: Optional[Any] = None
    error_message: Optional[str] = None
    steps: list[StepExecutionSummary] = Field(default_factory=list)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Filtres de Recherche
# ---------------------------------------------------------------------------

class ExecutionFilterParams(BaseModel):
    consumer_id: Optional[int] = None
    flow_id: Optional[int] = None
    status: Optional[RequestStatusEnum] = None
    limit: int = Field(50, ge=1, le=500)
    offset: int = Field(0, ge=0)