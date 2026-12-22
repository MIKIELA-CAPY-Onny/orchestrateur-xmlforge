"""
app/schemas/auth_schema.py
===========================
Modèles Pydantic v2 pour l'authentification, la gestion des utilisateurs,
les rôles RBAC, les sessions et les clés API consommateurs.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.permissions import Role
from app.core.security import is_valid_email, validate_password_policy


class UserRoleEnum(str, Enum):
    """Rôles utilisateurs autorisés dans la plateforme."""
    ADMIN = Role.ADMIN
    PROVIDER = Role.PROVIDER
    CONSUMER = Role.CONSUMER
    SUPERVISOR = Role.SUPERVISOR


# ---------------------------------------------------------------------------
# Schémas Rôles
# ---------------------------------------------------------------------------

class RoleBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=50, description="Nom unique du rôle")
    description: Optional[str] = Field(None, max_length=255, description="Description du rôle")

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class RoleRead(RoleBase):
    id: int = Field(..., description="Identifiant unique du rôle")
    created_at: Optional[datetime] = Field(None, description="Date de création")


# ---------------------------------------------------------------------------
# Schémas Utilisateurs
# ---------------------------------------------------------------------------

class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=100, description="Nom d'utilisateur unique")
    email: str = Field(..., min_length=5, max_length=255, description="Adresse email valide")
    first_name: Optional[str] = Field(None, max_length=100, description="Prénom")
    last_name: Optional[str] = Field(None, max_length=100, description="Nom de famille")
    is_active: bool = Field(True, description="Indicateur d'activation du compte")

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, v: str) -> str:
        clean_email = v.strip().lower()
        if not is_valid_email(clean_email):
            raise ValueError(f"L'adresse email '{v}' n'est pas valide.")
        return clean_email

    @field_validator("username")
    @classmethod
    def validate_username_format(cls, v: str) -> str:
        clean = v.strip()
        if not clean.replace("_", "").replace("-", "").isalnum():
            raise ValueError("Le nom d'utilisateur ne doit contenir que des caractères alphanumériques, tirets ou underscores.")
        return clean


class UserCreate(UserBase):
    password: str = Field(..., min_length=8, max_length=72, description="Mot de passe en clair conforme à la politique de sécurité")
    role_id: int = Field(..., ge=1, description="Identifiant du rôle assigné")

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        valid, msg = validate_password_policy(v)
        if not valid:
            raise ValueError(msg)
        return v


class UserUpdate(BaseModel):
    email: Optional[str] = Field(None, min_length=5, max_length=255)
    first_name: Optional[str] = Field(None, max_length=100)
    last_name: Optional[str] = Field(None, max_length=100)
    is_active: Optional[bool] = Field(None)
    role_id: Optional[int] = Field(None, ge=1)

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean_email = v.strip().lower()
        if not is_valid_email(clean_email):
            raise ValueError(f"L'adresse email '{v}' n'est pas valide.")
        return clean_email


class UserPasswordUpdate(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=72, description="Mot de passe actuel")
    new_password: str = Field(..., min_length=8, max_length=72, description="Nouveau mot de passe")

    @field_validator("new_password")
    @classmethod
    def validate_new_password_strength(cls, v: str) -> str:
        valid, msg = validate_password_policy(v)
        if not valid:
            raise ValueError(msg)
        return v


class UserRead(UserBase):
    id: int
    role_id: int
    last_login: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class UserWithRoleRead(UserRead):
    role_name: str = Field(..., description="Nom du rôle (ADMIN, PROVIDER, CONSUMER, SUPERVISOR)")


# ---------------------------------------------------------------------------
# Schémas Connexion & Session
# ---------------------------------------------------------------------------

class LoginRequest(BaseModel):
    username_or_email: str = Field(..., min_length=3, max_length=255, description="Nom d'utilisateur ou adresse email")
    password: str = Field(..., min_length=1, max_length=72, description="Mot de passe de l'utilisateur")

    model_config = ConfigDict(str_strip_whitespace=True)


class LoginResponse(BaseModel):
    token: str = Field(..., description="Jeton de session signé")
    user: UserWithRoleRead
    expires_at: datetime
    message: str = "Authentification réussie"


class SessionRead(BaseModel):
    id: int
    session_token: str
    user_id: int
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    expires_at: datetime
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class SessionWithUserRead(SessionRead):
    username: str
    email: str
    role_name: str


class AuthStatusResponse(BaseModel):
    authenticated: bool
    user: Optional[UserWithRoleRead] = None
    permissions: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Schémas Clés API Consommateurs
# ---------------------------------------------------------------------------

class ApiKeyCreate(BaseModel):
    consumer_id: int = Field(..., ge=1, description="Identifiant du profil consommateur")
    key_name: str = Field("Default API Key", min_length=2, max_length=100, description="Nom descriptif de la clé")
    expires_at: Optional[datetime] = Field(None, description="Date d'expiration optionnelle")

    model_config = ConfigDict(str_strip_whitespace=True)


class ApiKeyRead(BaseModel):
    id: int
    consumer_id: int
    key_name: str
    api_key: str = Field(..., description="Clé publique")
    is_active: bool
    expires_at: Optional[datetime] = None
    last_used_at: Optional[datetime] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class ApiKeyCreatedResponse(ApiKeyRead):
    api_secret: str = Field(..., description="Secret d'API généré en clair, affiché une seule fois à la création")


class ApiKeyValidationRequest(BaseModel):
    api_key: str = Field(..., min_length=10, max_length=100)
    api_secret: Optional[str] = Field(None, min_length=10, max_length=100)
