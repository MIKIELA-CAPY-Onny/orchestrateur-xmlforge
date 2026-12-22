"""
app/schemas/flow_schema.py
==========================
Modèles Pydantic v2 pour les flux d'orchestration (flows) et leurs étapes (steps).
"""

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StepExecutionTypeEnum(str, Enum):
    SEQUENTIAL = "SEQUENTIAL"
    PARALLEL = "PARALLEL"


# ---------------------------------------------------------------------------
# Étapes de Flux (Flow Steps)
# ---------------------------------------------------------------------------

class FlowStepBase(BaseModel):
    step_order: int = Field(..., ge=1, le=100, description="Position ordonnée de l'étape")
    step_name: str = Field(..., min_length=2, max_length=100, description="Nom descriptif de l'étape")
    microservice_id: int = Field(..., ge=1, description="Identifiant du microservice invoqué")
    operation_name: str = Field(..., min_length=1, max_length=100, description="Opération ciblée (REST endpoint ou SOAP operation)")
    execution_type: StepExecutionTypeEnum = Field(StepExecutionTypeEnum.SEQUENTIAL, description="Type d'exécution")
    input_mapping: Optional[str] = Field(None, description="Expression ou mapping JSON/XPath pour les paramètres d'entrée")
    output_mapping: Optional[str] = Field(None, description="Expression de projection de la réponse")
    condition_expr: Optional[str] = Field(None, description="Condition préalable requise pour exécuter l'étape")
    timeout_ms: int = Field(30000, ge=100, le=300000, description="Timeout spécifique de l'étape en ms")

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class FlowStepCreate(FlowStepBase):
    pass


class FlowStepUpdate(BaseModel):
    step_order: Optional[int] = Field(None, ge=1, le=100)
    step_name: Optional[str] = Field(None, min_length=2, max_length=100)
    microservice_id: Optional[int] = Field(None, ge=1)
    operation_name: Optional[str] = Field(None, min_length=1, max_length=100)
    execution_type: Optional[StepExecutionTypeEnum] = None
    input_mapping: Optional[str] = None
    output_mapping: Optional[str] = None
    condition_expr: Optional[str] = None
    timeout_ms: Optional[int] = Field(None, ge=100, le=300000)

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class FlowStepRead(FlowStepBase):
    id: int
    flow_id: int
    created_at: Optional[datetime] = None


class FlowStepWithServiceRead(FlowStepRead):
    service_name: str = Field(..., description="Code du microservice (ex: svc-users)")
    service_type: str = Field(..., description="REST ou SOAP")
    base_url: str = Field(..., description="URL de base du service")


# ---------------------------------------------------------------------------
# Flux d'Orchestration (Orchestration Flows)
# ---------------------------------------------------------------------------

class OrchestrationFlowBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=150, description="Code unique du flux (ex: flow-demo-sequentielle)")
    display_name: str = Field(..., min_length=2, max_length=150, description="Titre convivial")
    description: Optional[str] = Field(None, description="Description du scénario métier orchestré")
    timeout_ms: int = Field(30000, ge=500, le=600000, description="Délai maximum global du flux")
    is_active: bool = Field(True, description="Indique si le flux est activé")

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)

    @field_validator("name")
    @classmethod
    def validate_flow_name(cls, v: str) -> str:
        clean = v.strip().lower()
        if not clean.replace("-", "").replace("_", "").isalnum():
            raise ValueError("Le code du flux ne doit contenir que des lettres, chiffres, tirets ou underscores.")
        return clean


class OrchestrationFlowCreate(OrchestrationFlowBase):
    steps: list[FlowStepCreate] = Field(default_factory=list, description="Liste ordonnée des étapes composant le flux")

    @field_validator("steps")
    @classmethod
    def validate_steps_order(cls, steps: list[FlowStepCreate]) -> list[FlowStepCreate]:
        if not steps:
            return steps
        orders = [s.step_order for s in steps]
        if len(orders) != len(set(orders)):
            raise ValueError("Chaque étape du flux doit posséder un numéro 'step_order' unique.")
        return sorted(steps, key=lambda s: s.step_order)


class OrchestrationFlowUpdate(BaseModel):
    display_name: Optional[str] = Field(None, min_length=2, max_length=150)
    description: Optional[str] = None
    timeout_ms: Optional[int] = Field(None, ge=500, le=600000)
    is_active: Optional[bool] = None

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class OrchestrationFlowRead(OrchestrationFlowBase):
    id: int
    created_by: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class OrchestrationFlowDetailRead(OrchestrationFlowRead):
    creator_username: Optional[str] = None
    steps: list[FlowStepWithServiceRead] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Schémas de Validation et d'Import/Export XML
# ---------------------------------------------------------------------------

class FlowValidationResult(BaseModel):
    is_valid: bool
    flow_name: str
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    step_count: int = 0
    execution_plan: list[dict[str, Any]] = Field(default_factory=list)


class FlowImportXmlRequest(BaseModel):
    xml_content: str = Field(..., min_length=10, description="Document XML décrivant le flux d'orchestration")


class FlowExportXmlResponse(BaseModel):
    flow_id: int
    flow_name: str
    xml_content: str