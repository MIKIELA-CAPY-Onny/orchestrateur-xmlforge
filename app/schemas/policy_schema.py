"""
app/schemas/policy_schema.py
============================
Modèles Pydantic v2 pour les politiques de Load Balancing, de Retry et de Routage.
"""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LoadBalancingTypeEnum(str, Enum):
    ROUND_ROBIN = "ROUND_ROBIN"
    WEIGHTED = "WEIGHTED"
    RANDOM = "RANDOM"
    LEAST_CONNECTIONS = "LEAST_CONNECTIONS"
    FAILOVER = "FAILOVER"


# ---------------------------------------------------------------------------
# Politiques de Load Balancing
# ---------------------------------------------------------------------------

class LoadBalancingPolicyBase(BaseModel):
    microservice_id: int = Field(..., ge=1, description="Microservice cible")
    policy_type: LoadBalancingTypeEnum = Field(LoadBalancingTypeEnum.ROUND_ROBIN, description="Algorithme de distribution")
    is_active: bool = Field(True, description="Politique active")

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class LoadBalancingPolicyCreate(LoadBalancingPolicyBase):
    pass


class LoadBalancingPolicyUpdate(BaseModel):
    policy_type: Optional[LoadBalancingTypeEnum] = None
    is_active: Optional[bool] = None

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class LoadBalancingPolicyRead(LoadBalancingPolicyBase):
    id: int
    created_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Politiques de Réessai (Retry)
# ---------------------------------------------------------------------------

class RetryPolicyBase(BaseModel):
    microservice_id: int = Field(..., ge=1)
    max_attempts: int = Field(3, ge=1, le=10, description="Nombre maximal de tentatives")
    delay_ms: int = Field(1000, ge=100, le=60000, description="Délai initial en millisecondes")
    backoff_factor: float = Field(1.5, ge=1.0, le=5.0, description="Facteur d'accroissement exponentiel")
    is_active: bool = Field(True)

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class RetryPolicyCreate(RetryPolicyBase):
    pass


class RetryPolicyUpdate(BaseModel):
    max_attempts: Optional[int] = Field(None, ge=1, le=10)
    delay_ms: Optional[int] = Field(None, ge=100, le=60000)
    backoff_factor: Optional[float] = Field(None, ge=1.0, le=5.0)
    is_active: Optional[bool] = None

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class RetryPolicyRead(RetryPolicyBase):
    id: int
    created_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Règles de Routage
# ---------------------------------------------------------------------------

class RoutingRuleBase(BaseModel):
    microservice_id: int = Field(..., ge=1, description="Microservice source")
    rule_name: str = Field(..., min_length=2, max_length=100, description="Nom de la règle")
    condition_expr: str = Field(..., min_length=1, description="Expression de condition évaluée")
    target_microservice_id: int = Field(..., ge=1, description="Microservice destination cible")
    priority: int = Field(10, ge=1, le=1000, description="Ordre d'évaluation prioritaire")
    is_active: bool = Field(True)

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class RoutingRuleCreate(RoutingRuleBase):
    pass


class RoutingRuleUpdate(BaseModel):
    rule_name: Optional[str] = Field(None, min_length=2, max_length=100)
    condition_expr: Optional[str] = Field(None, min_length=1)
    target_microservice_id: Optional[int] = Field(None, ge=1)
    priority: Optional[int] = Field(None, ge=1, le=1000)
    is_active: Optional[bool] = None

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class RoutingRuleRead(RoutingRuleBase):
    id: int
    created_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Vue Globale des Politiques d'un Service
# ---------------------------------------------------------------------------

class ServicePoliciesRead(BaseModel):
    microservice_id: int
    microservice_name: str
    load_balancing: Optional[LoadBalancingPolicyRead] = None
    retry_policy: Optional[RetryPolicyRead] = None
    routing_rules: list[RoutingRuleRead] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)