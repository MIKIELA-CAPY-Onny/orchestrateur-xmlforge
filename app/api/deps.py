"""
app/api/deps.py
===============
Dépendances FastAPI injectables pour la base de données, les repositories,
l'authentification utilisateur et consommateur, et la vérification RBAC.
"""

from collections.abc import Callable
from typing import Any, Optional

from fastapi import Depends, Header, HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.exceptions import (
    AuthenticationError,
    PermissionDeniedError,
    SessionExpiredError,
)
from app.core.logging_config import get_logger
from app.core.permissions import Permission, Role, role_has_permission
from app.core.security import extract_session_token, from_db_timestamp, utcnow
from app.db.repositories.auth_repo import AuthRepository
from app.db.repositories.execution_repo import ExecutionRepository
from app.db.repositories.flow_repo import FlowRepository
from app.db.repositories.monitoring_repo import MonitoringRepository
from app.db.repositories.policy_repo import PolicyRepository
from app.db.repositories.registry_repo import RegistryRepository
from app.db.xml_manager import XmlManager, get_xml_manager
from app.db.xmlforge_client import XmlForgeClient, get_client

logger = get_logger("app.api.deps")
settings = get_settings()

http_bearer_scheme = HTTPBearer(auto_error=False)
api_key_header_scheme = APIKeyHeader(name=settings.API_KEY_HEADER_NAME, auto_error=False)


# ---------------------------------------------------------------------------
# Dépendances Client et Repositories
# ---------------------------------------------------------------------------

def get_db_client() -> XmlForgeClient:
    """Fournit une instance du client de base de données XMLForge."""
    import app.db.xmlforge_client as xmlforge_client_module

    return xmlforge_client_module.get_client()


def get_auth_repo(client: XmlForgeClient = Depends(get_db_client)) -> AuthRepository:
    return AuthRepository(client)


def get_registry_repo(client: XmlForgeClient = Depends(get_db_client)) -> RegistryRepository:
    return RegistryRepository(client)


def get_policy_repo(client: XmlForgeClient = Depends(get_db_client)) -> PolicyRepository:
    return PolicyRepository(client)


def get_flow_repo(client: XmlForgeClient = Depends(get_db_client)) -> FlowRepository:
    return FlowRepository(client)


def get_execution_repo(client: XmlForgeClient = Depends(get_db_client)) -> ExecutionRepository:
    return ExecutionRepository(client)


def get_monitoring_repo(client: XmlForgeClient = Depends(get_db_client)) -> MonitoringRepository:
    return MonitoringRepository(client)


def get_xml_mgmt() -> XmlManager:
    return get_xml_manager()


# ---------------------------------------------------------------------------
# Extraction et Résolution de l'Utilisateur Connecté
# ---------------------------------------------------------------------------

def get_current_user_optional(
    request: Request,
    bearer: Optional[HTTPAuthorizationCredentials] = Security(http_bearer_scheme),
    auth_repo: AuthRepository = Depends(get_auth_repo),
) -> Optional[dict[str, Any]]:
    """
    Extrait l'utilisateur connecté via le cookie de session ou le header Bearer.
    Renvoie None si aucun jeton n'est présent ou s'il est invalide.
    """
    token_str: Optional[str] = None

    # 1. Vérification dans le cookie de session
    cookie_token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if cookie_token:
        token_str = cookie_token

    # 2. Vérification dans le header Authorization: Bearer <token>
    if not token_str and bearer:
        token_str = bearer.credentials

    if not token_str:
        return None

    # Extraction et validation de la signature cryptographique HMAC
    raw_token = extract_session_token(token_str)
    if not raw_token:
        return None

    session_row = auth_repo.get_session_by_token(raw_token)
    if not session_row:
        return None

    # Vérification de l'expiration
    expires_at = session_row.get("expires_at")
    if isinstance(expires_at, str):
        expires_at_dt = from_db_timestamp(expires_at)
    else:
        expires_at_dt = expires_at

    if expires_at_dt and expires_at_dt < utcnow():
        auth_repo.delete_session(raw_token)
        return None

    user = auth_repo.get_user_by_id(int(session_row["user_id"]))
    if not user or not user.get("is_active"):
        return None

    # Enrichissement avec le nom du rôle
    role = auth_repo.get_role_by_id(int(user["role_id"]))
    user["role_name"] = role["name"] if role else Role.CONSUMER.value
    user["session_token"] = raw_token

    return user


def get_current_user(
    current_user: Optional[dict[str, Any]] = Depends(get_current_user_optional),
) -> dict[str, Any]:
    """Exige un utilisateur connecté authentifié, sinon lève une erreur HTTP 401."""
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expirée ou non authentifiée.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return current_user


def get_current_active_user(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Vérifie que le compte utilisateur est actif."""
    if not current_user.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ce compte utilisateur est désactivé.",
        )
    return current_user


# ---------------------------------------------------------------------------
# Contrôle des Permissions RBAC
# ---------------------------------------------------------------------------

def require_perm(permission: Permission) -> Callable:
    """Fabrique de dépendance FastAPI pour vérifier une permission RBAC précise."""
    def _perm_checker(
        current_user: dict[str, Any] = Depends(get_current_active_user),
    ) -> dict[str, Any]:
        role_str = current_user.get("role_name", "")
        try:
            user_role = Role(role_str)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Rôle utilisateur inconnu : {role_str}",
            )

        if not role_has_permission(user_role, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission insuffisante. Requis : '{permission.value}'.",
            )
        return current_user

    return _perm_checker


# ---------------------------------------------------------------------------
# Authentification Consommateur par Clé API
# ---------------------------------------------------------------------------

def get_api_key_consumer(
    api_key: Optional[str] = Security(api_key_header_scheme),
    api_secret: Optional[str] = Header(None, alias="X-API-Secret"),
    auth_repo: AuthRepository = Depends(get_auth_repo),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> dict[str, Any]:
    """
    Authentifie une application cliente via son header X-API-Key (et X-API-Secret optionnel).
    Renvoie les métadonnées de la clé et du profil consommateur rattaché.
    """
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="En-tête de clé API manquant (X-API-Key).",
        )

    cred = auth_repo.verify_api_key(api_key, api_secret)
    if not cred:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Clé API ou secret invalide, révoqué ou expiré.",
        )

    consumer = registry_repo.get_consumer_by_id(int(cred["consumer_id"]))
    if not consumer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profil consommateur associé à cette clé introuvable.",
        )

    return {
        "api_credential_id": cred["id"],
        "consumer_id": consumer["id"],
        "consumer_app_name": consumer["app_name"],
        "consumer_user_id": consumer["user_id"],
    }


# ---------------------------------------------------------------------------
# Authentification Polyvalente (Session Utilisateur OU Clé API)
# ---------------------------------------------------------------------------

def get_authenticated_actor(
    request: Request,
    bearer: Optional[HTTPAuthorizationCredentials] = Security(http_bearer_scheme),
    api_key: Optional[str] = Security(api_key_header_scheme),
    api_secret: Optional[str] = Header(None, alias="X-API-Secret"),
    auth_repo: AuthRepository = Depends(get_auth_repo),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
) -> dict[str, Any]:
    """
    Authentifie l'appelant via Session Utilisateur OU Clé API Consommateur.
    Requis pour les endpoints de déclenchement d'exécution de flux.
    """
    # 1. Tentative par Clé API
    if api_key:
        cred = auth_repo.verify_api_key(api_key, api_secret)
        if cred:
            consumer = registry_repo.get_consumer_by_id(int(cred["consumer_id"]))
            if consumer:
                return {
                    "actor_type": "API_KEY",
                    "consumer_id": int(consumer["id"]),
                    "consumer_app_name": consumer["app_name"],
                    "user_id": int(consumer["user_id"]),
                    "role_name": Role.CONSUMER.value,
                }

    # 2. Tentative par Session Utilisateur
    user = get_current_user_optional(request, bearer, auth_repo)
    if user:
        consumer_id = auth_repo.get_consumer_id_for_user(int(user["id"]))
        return {
            "actor_type": "USER_SESSION",
            "consumer_id": consumer_id,
            "consumer_app_name": user.get("username"),
            "user_id": int(user["id"]),
            "role_name": user.get("role_name", Role.CONSUMER.value),
        }

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentification requise via session utilisateur ou en-tête X-API-Key.",
    )