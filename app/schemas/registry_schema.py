"""
app/schemas/registry_schema.py
==============================
Modèles Pydantic v2 pour le registre des services, instances, endpoints,
descriptions WSDL et configurations dynamiques.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ServiceTypeEnum(str, Enum):
    REST = "REST"
    SOAP = "SOAP"


class ServiceStatusEnum(str, Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    DEPRECATED = "DEPRECATED"
    MAINTENANCE = "MAINTENANCE"


class InstanceStatusEnum(str, Enum):
    UP = "UP"
    DOWN = "DOWN"
    STARTING = "STARTING"
    STOPPED = "STOPPED"
    UNKNOWN = "UNKNOWN"


class HttpMethodEnum(str, Enum):
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    DELETE = "DELETE"
    PATCH = "PATCH"
    HEAD = "HEAD"
    OPTIONS = "OPTIONS"


# ---------------------------------------------------------------------------
# Catégories de Services
# ---------------------------------------------------------------------------

class ServiceCategoryBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=100, description="Nom de la catégorie")
    description: Optional[str] = Field(None, max_length=255, description="Description")

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class ServiceCategoryCreate(ServiceCategoryBase):
    pass


class ServiceCategoryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    description: Optional[str] = Field(None, max_length=255)

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class ServiceCategoryRead(ServiceCategoryBase):
    id: int
    created_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Profils Fournisseurs et Consommateurs
# ---------------------------------------------------------------------------

class ProviderBase(BaseModel):
    user_id: int = Field(..., ge=1, description="Identifiant du compte utilisateur rattaché")
    company_name: str = Field(..., min_length=2, max_length=150, description="Nom de l'organisation")
    contact_email: Optional[str] = Field(None, max_length=255, description="Email de contact")
    website_url: Optional[str] = Field(None, max_length=255, description="Site web")

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class ProviderCreate(ProviderBase):
    pass


class ProviderUpdate(BaseModel):
    company_name: Optional[str] = Field(None, min_length=2, max_length=150)
    contact_email: Optional[str] = Field(None, max_length=255)
    website_url: Optional[str] = Field(None, max_length=255)

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class ProviderRead(ProviderBase):
    id: int
    created_at: Optional[datetime] = None


class ConsumerBase(BaseModel):
    user_id: int = Field(..., ge=1, description="Identifiant du compte utilisateur rattaché")
    app_name: str = Field(..., min_length=2, max_length=150, description="Nom de l'application cliente")
    description: Optional[str] = Field(None, max_length=255, description="Description")

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class ConsumerCreate(ConsumerBase):
    pass


class ConsumerUpdate(BaseModel):
    app_name: Optional[str] = Field(None, min_length=2, max_length=150)
    description: Optional[str] = Field(None, max_length=255)

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class ConsumerRead(ConsumerBase):
    id: int
    created_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Microservices
# ---------------------------------------------------------------------------

class MicroserviceBase(BaseModel):
    provider_id: int = Field(..., ge=1, description="Identifiant du fournisseur propriétaire")
    category_id: Optional[int] = Field(None, ge=1, description="Identifiant de la catégorie de service")
    name: str = Field(..., min_length=2, max_length=150, description="Code unique du microservice (ex: svc-users)")
    display_name: str = Field(..., min_length=2, max_length=150, description="Nom affiché dans le catalogue")
    description: Optional[str] = Field(None, description="Description détaillée")
    service_type: ServiceTypeEnum = Field(ServiceTypeEnum.REST, description="Type de protocole (REST ou SOAP)")
    base_url: str = Field(..., min_length=5, max_length=255, description="URL de base racine")
    version: str = Field("1.0.0", min_length=1, max_length=20, description="Version sémantique")
    status: ServiceStatusEnum = Field(ServiceStatusEnum.ACTIVE, description="Statut opérationnel")

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)

    @field_validator("base_url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        clean = v.strip().rstrip("/")
        if not (clean.startswith("http://") or clean.startswith("https://")):
            raise ValueError("L'URL de base doit débuter par 'http://' ou 'https://'.")
        return clean


class MicroserviceCreate(MicroserviceBase):
    pass


class MicroserviceUpdate(BaseModel):
    category_id: Optional[int] = Field(None, ge=1)
    display_name: Optional[str] = Field(None, min_length=2, max_length=150)
    description: Optional[str] = None
    service_type: Optional[ServiceTypeEnum] = None
    base_url: Optional[str] = Field(None, min_length=5, max_length=255)
    version: Optional[str] = Field(None, min_length=1, max_length=20)
    status: Optional[ServiceStatusEnum] = None

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)

    @field_validator("base_url")
    @classmethod
    def validate_url(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip().rstrip("/")
        if not (clean.startswith("http://") or clean.startswith("https://")):
            raise ValueError("L'URL de base doit débuter par 'http://' ou 'https://'.")
        return clean


class MicroserviceRead(MicroserviceBase):
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Instances de Service
# ---------------------------------------------------------------------------

class ServiceInstanceBase(BaseModel):
    microservice_id: int = Field(..., ge=1)
    instance_code: str = Field(..., min_length=2, max_length=100, description="Code unique de l'instance")
    host: str = Field(..., min_length=1, max_length=100, description="Nom d'hôte ou adresse IP")
    port: int = Field(..., ge=1, le=65535, description="Numéro de port TCP")
    status: InstanceStatusEnum = Field(InstanceStatusEnum.UP, description="État de santé réseau")
    weight: int = Field(1, ge=1, le=100, description="Poids de distribution pour le Load Balancing")

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class ServiceInstanceCreate(ServiceInstanceBase):
    pass


class ServiceInstanceUpdate(BaseModel):
    host: Optional[str] = Field(None, min_length=1, max_length=100)
    port: Optional[int] = Field(None, ge=1, le=65535)
    status: Optional[InstanceStatusEnum] = None
    weight: Optional[int] = Field(None, ge=1, le=100)

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class ServiceInstanceRead(ServiceInstanceBase):
    id: int
    last_health_check: Optional[datetime] = None
    created_at: Optional[datetime] = None


class InstanceHeartbeat(BaseModel):
    instance_id: int = Field(..., ge=1)
    status: InstanceStatusEnum = Field(InstanceStatusEnum.UP)
    response_time_ms: Optional[int] = Field(None, ge=0)
    details: Optional[str] = Field(None, max_length=500)


# ---------------------------------------------------------------------------
# Endpoints REST
# ---------------------------------------------------------------------------

class ServiceEndpointBase(BaseModel):
    microservice_id: int = Field(..., ge=1)
    path: str = Field(..., min_length=1, max_length=255, description="Chemin d'accès relatif (ex: /api/users/verify)")
    http_method: HttpMethodEnum = Field(HttpMethodEnum.GET, description="Verbe HTTP")
    operation_name: str = Field(..., min_length=2, max_length=100, description="Nom logique de l'opération")
    description: Optional[str] = Field(None, max_length=255)
    input_format: str = Field("JSON", max_length=20)
    output_format: str = Field("JSON", max_length=20)

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)

    @field_validator("path")
    @classmethod
    def validate_path(cls, v: str) -> str:
        clean = v.strip()
        if not clean.startswith("/"):
            clean = "/" + clean
        return clean


class ServiceEndpointCreate(ServiceEndpointBase):
    pass


class ServiceEndpointUpdate(BaseModel):
    path: Optional[str] = Field(None, min_length=1, max_length=255)
    http_method: Optional[HttpMethodEnum] = None
    operation_name: Optional[str] = Field(None, min_length=2, max_length=100)
    description: Optional[str] = Field(None, max_length=255)
    input_format: Optional[str] = Field(None, max_length=20)
    output_format: Optional[str] = Field(None, max_length=20)

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class ServiceEndpointRead(ServiceEndpointBase):
    id: int
    created_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Métadonnées WSDL (SOAP)
# ---------------------------------------------------------------------------

class WsdlDescriptionBase(BaseModel):
    microservice_id: int = Field(..., ge=1)
    wsdl_url: Optional[str] = Field(None, max_length=255, description="URL d'accès au WSDL")
    target_namespace: Optional[str] = Field(None, max_length=255, description="Espace de nommage cible")
    service_name: Optional[str] = Field(None, max_length=150, description="Nom du service WSDL")
    port_name: Optional[str] = Field(None, max_length=150, description="Nom du port WSDL")
    raw_wsdl: Optional[str] = Field(None, description="Contenu XML brut du fichier WSDL")

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class WsdlDescriptionCreate(WsdlDescriptionBase):
    pass


class WsdlDescriptionUpdate(BaseModel):
    wsdl_url: Optional[str] = Field(None, max_length=255)
    target_namespace: Optional[str] = Field(None, max_length=255)
    service_name: Optional[str] = Field(None, max_length=150)
    port_name: Optional[str] = Field(None, max_length=150)
    raw_wsdl: Optional[str] = None

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class WsdlDescriptionRead(WsdlDescriptionBase):
    id: int
    created_at: Optional[datetime] = None


class WsdlOperationBase(BaseModel):
    wsdl_id: int = Field(..., ge=1)
    operation_name: str = Field(..., min_length=1, max_length=150)
    soap_action: Optional[str] = Field(None, max_length=255)
    input_message: Optional[str] = Field(None, max_length=150)
    output_message: Optional[str] = Field(None, max_length=150)
    input_schema: Optional[str] = None
    output_schema: Optional[str] = None

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class WsdlOperationCreate(WsdlOperationBase):
    pass


class WsdlOperationRead(WsdlOperationBase):
    id: int
    created_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Configurations Dynamiques
# ---------------------------------------------------------------------------

class ServiceConfigurationBase(BaseModel):
    microservice_id: int = Field(..., ge=1)
    config_key: str = Field(..., min_length=1, max_length=100)
    config_value: str = Field(..., description="Valeur de la configuration")
    is_encrypted: bool = Field(False)

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class ServiceConfigurationCreate(ServiceConfigurationBase):
    pass


class ServiceConfigurationUpdate(BaseModel):
    config_value: str = Field(..., description="Nouvelle valeur")
    is_encrypted: Optional[bool] = None

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class ServiceConfigurationRead(ServiceConfigurationBase):
    id: int
    updated_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Schémas Complets / Vues Agrégées
# ---------------------------------------------------------------------------

class MicroserviceDetailRead(MicroserviceRead):
    category_name: Optional[str] = None
    provider_company: Optional[str] = None
    instances: list[ServiceInstanceRead] = Field(default_factory=list)
    endpoints: list[ServiceEndpointRead] = Field(default_factory=list)
    wsdl_description: Optional[WsdlDescriptionRead] = None
    wsdl_operations: list[WsdlOperationRead] = Field(default_factory=list)
    configurations: list[ServiceConfigurationRead] = Field(default_factory=list)


class RegistryFilterParams(BaseModel):
    category_id: Optional[int] = None
    provider_id: Optional[int] = None
    service_type: Optional[ServiceTypeEnum] = None
    status: Optional[ServiceStatusEnum] = None
    search: Optional[str] = None