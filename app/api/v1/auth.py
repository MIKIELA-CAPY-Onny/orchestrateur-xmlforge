"""
app/api/v1/auth.py
==================
Routes API pour l'authentification, les sessions, les comptes utilisateurs,
les rôles RBAC et la gestion des clés API consommateurs.
"""

import secrets
from datetime import timedelta
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.api.deps import (
    get_auth_repo,
    get_current_active_user,
    get_current_user,
    get_monitoring_repo,
    require_perm,
)
from app.core.config import get_settings
from app.core.permissions import Permission, permissions_for_role
from app.core.security import (
    hash_password,
    sign_session_token,
    to_db_timestamp,
    utcnow,
    verify_password,
)
from app.db.repositories.auth_repo import AuthRepository
from app.db.repositories.monitoring_repo import MonitoringRepository
from app.schemas.auth_schema import (
    ApiKeyCreate,
    ApiKeyCreatedResponse,
    ApiKeyRead,
    AuthStatusResponse,
    LoginRequest,
    LoginResponse,
    RoleRead,
    UserCreate,
    UserPasswordUpdate,
    UserRead,
    UserUpdate,
    UserWithRoleRead,
)

router = APIRouter(prefix="/auth", tags=["Authentification & Utilisateurs"])
settings = get_settings()


def _display_username(row: dict[str, Any]) -> str:
    """La table users n'a pas de colonne username : derive un nom d'affichage de l'email."""
    return row.get("username") or str(row.get("email") or "").split("@")[0] or "user"


# ---------------------------------------------------------------------------
# Connexion & Déconnexion
# ---------------------------------------------------------------------------

@router.post("/login", response_model=LoginResponse, summary="Connexion utilisateur")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    auth_repo: AuthRepository = Depends(get_auth_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> LoginResponse:
    """Authentifie un utilisateur avec son mot de passe et initialise une session signée."""
    user = auth_repo.get_user_by_username_or_email(payload.username_or_email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiants d'accès incorrects.",
        )

    if not user.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ce compte utilisateur est suspendu.",
        )

    if not verify_password(payload.password, user["password_hash"]):
        monitoring_repo.create_audit_log(
            user_id=int(user["id"]),
            action="LOGIN_FAILED",
            entity_type="USER",
            entity_id=int(user["id"]),
            details="Tentative de mot de passe invalide.",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiants d'accès incorrects.",
        )

    # Récupération du rôle
    role = auth_repo.get_role_by_id(int(user["role_id"]))
    role_name = role["name"] if role else "CONSUMER"

    # Création de la session
    expires_at = utcnow() + timedelta(minutes=settings.SESSION_EXPIRE_MINUTES)
    raw_token = secrets.token_urlsafe(32)
    auth_repo.create_session(
        user_id=int(user["id"]),
        token=raw_token,
        expires_at=expires_at,
    )

    auth_repo.update_last_login(int(user["id"]), utcnow())
    signed_token = sign_session_token(raw_token)

    # Définition du cookie de session HTTPOnly sécurisé
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=signed_token,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        max_age=settings.SESSION_EXPIRE_MINUTES * 60,
    )

    monitoring_repo.create_audit_log(
        user_id=int(user["id"]),
        action="LOGIN_SUCCESS",
        entity_type="USER",
        entity_id=int(user["id"]),
        details="Connexion reussie."
    )

    user_data = UserWithRoleRead(
        id=int(user["id"]),
        username=_display_username(user),
        email=user["email"],
        first_name=user.get("first_name"),
        last_name=user.get("last_name"),
        is_active=bool(user["is_active"]),
        role_id=int(user["role_id"]),
        role_name=role_name,
        last_login=user.get("last_login"),
        created_at=user.get("created_at"),
        updated_at=user.get("updated_at"),
    )

    return LoginResponse(
        token=signed_token,
        user=user_data,
        expires_at=expires_at,
        message="Authentification réussie.",
    )


@router.post("/logout", summary="Déconnexion utilisateur")
def logout(
    request: Request,
    response: Response,
    current_user: dict[str, Any] = Depends(get_current_user),
    auth_repo: AuthRepository = Depends(get_auth_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> dict[str, str]:
    """Invalide la session active et supprime le cookie d'authentification."""
    token = current_user.get("session_token")
    if token:
        auth_repo.delete_session(token)

    response.delete_cookie(key=settings.SESSION_COOKIE_NAME)

    monitoring_repo.create_audit_log(
        user_id=int(current_user["id"]),
        action="LOGOUT",
        entity_type="USER",
        entity_id=int(current_user["id"]),
        details="Déconnexion de l'utilisateur.")

    return {"message": "Déconnexion effectuée avec succès."}


@router.get("/me", response_model=AuthStatusResponse, summary="Profil de l'utilisateur connecté")
def get_current_user_profile(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> AuthStatusResponse:
    """Restitue les informations détaillées de l'utilisateur et ses permissions effectives."""
    role_name = current_user.get("role_name", "CONSUMER")
    user_read = UserWithRoleRead(
        id=int(current_user["id"]),
        username=_display_username(current_user),
        email=current_user["email"],
        first_name=current_user.get("first_name"),
        last_name=current_user.get("last_name"),
        is_active=bool(current_user["is_active"]),
        role_id=int(current_user["role_id"]),
        role_name=role_name,
        last_login=current_user.get("last_login"),
        created_at=current_user.get("created_at"),
        updated_at=current_user.get("updated_at"),
    )
    perms = [p.value for p in permissions_for_role(role_name)]

    return AuthStatusResponse(
        authenticated=True,
        user=user_read,
        permissions=perms,
    )


@router.put("/me/password", summary="Modification du mot de passe personnel")
def update_own_password(
    payload: UserPasswordUpdate,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_active_user),
    auth_repo: AuthRepository = Depends(get_auth_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> dict[str, str]:
    """Permet à l'utilisateur connecté de modifier son mot de passe."""
    user = auth_repo.get_user_by_id(int(current_user["id"]))
    if not user or not verify_password(payload.current_password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Le mot de passe actuel est incorrect.",
        )

    new_hash = hash_password(payload.new_password)
    auth_repo.update_password(int(current_user["id"]), new_hash)

    monitoring_repo.create_audit_log(
        user_id=int(current_user["id"]),
        action="PASSWORD_CHANGE",
        entity_type="USER",
        entity_id=int(current_user["id"]),
        details="Modification du mot de passe personnel.")

    return {"message": "Mot de passe mis à jour avec succès."}


# ---------------------------------------------------------------------------
# Gestion Administrative des Utilisateurs
# ---------------------------------------------------------------------------

@router.get("/users", response_model=list[UserWithRoleRead], summary="Lister tous les utilisateurs")
def list_users(
    limit: int = 100,
    offset: int = 0,
    _: dict[str, Any] = Depends(require_perm(Permission.USERS_READ)),
    auth_repo: AuthRepository = Depends(get_auth_repo),
) -> list[UserWithRoleRead]:
    """Restitue la liste des comptes utilisateurs enregistrés."""
    users = auth_repo.list_users(limit=limit, offset=offset)
    return [
        UserWithRoleRead(
            id=int(u["id"]),
            username=_display_username(u),
            email=u["email"],
            first_name=u.get("first_name"),
            last_name=u.get("last_name"),
            is_active=bool(u["is_active"]),
            role_id=int(u["role_id"]),
            role_name=u.get("role_name", "UNKNOWN"),
            last_login=u.get("last_login"),
            created_at=u.get("created_at"),
            updated_at=u.get("updated_at"),
        )
        for u in users
    ]


@router.post("/users", response_model=UserRead, status_code=status.HTTP_201_CREATED, summary="Créer un utilisateur")
def create_user(
    payload: UserCreate,
    request: Request,
    current_admin: dict[str, Any] = Depends(require_perm(Permission.USERS_WRITE)),
    auth_repo: AuthRepository = Depends(get_auth_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> UserRead:
    """Crée un nouvel utilisateur avec validation de doublon et mot de passe sécurisé."""
    if auth_repo.get_user_by_email(payload.email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"L'adresse email '{payload.email}' est déjà utilisée.",
        )
    if not auth_repo.get_role_by_id(payload.role_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Rôle ID {payload.role_id} inexistant.",
        )

    password_hash = hash_password(payload.password)
    full_name = " ".join(x for x in [payload.first_name, payload.last_name] if x).strip()
    user_id = auth_repo.create_user(
        email=payload.email,
        full_name=full_name or payload.email.split("@")[0],
        password_hash=password_hash,
        role_id=payload.role_id,
        is_active=payload.is_active,
    )

    created_user = auth_repo.get_user_by_id(user_id)
    if not created_user:
        raise HTTPException(status_code=500, detail="Échec de la récupération de l'utilisateur créé.")

    monitoring_repo.create_audit_log(
        user_id=int(current_admin["id"]),
        action="USER_CREATE",
        entity_type="USER",
        entity_id=user_id,
        details=f"Création de l'utilisateur '{payload.username}' (Rôle: {payload.role_id}).")

    return UserRead(
        id=int(created_user["id"]),
        username=_display_username(created_user),
        email=created_user["email"],
        first_name=created_user.get("first_name"),
        last_name=created_user.get("last_name"),
        is_active=bool(created_user["is_active"]),
        role_id=int(created_user["role_id"]),
        last_login=created_user.get("last_login"),
        created_at=created_user.get("created_at"),
        updated_at=created_user.get("updated_at"),
    )


@router.get("/users/{user_id}", response_model=UserWithRoleRead, summary="Obtenir un utilisateur par son identifiant")
def get_user(
    user_id: int,
    _: dict[str, Any] = Depends(require_perm(Permission.USERS_READ)),
    auth_repo: AuthRepository = Depends(get_auth_repo),
) -> UserWithRoleRead:
    user = auth_repo.get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Utilisateur introuvable.")
    role = auth_repo.get_role_by_id(int(user["role_id"]))
    return UserWithRoleRead(
        id=int(user["id"]),
        username=_display_username(user),
        email=user["email"],
        first_name=user.get("first_name"),
        last_name=user.get("last_name"),
        is_active=bool(user["is_active"]),
        role_id=int(user["role_id"]),
        role_name=role["name"] if role else "UNKNOWN",
        last_login=user.get("last_login"),
        created_at=user.get("created_at"),
        updated_at=user.get("updated_at"),
    )


@router.put("/users/{user_id}", response_model=UserRead, summary="Modifier un utilisateur")
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    current_admin: dict[str, Any] = Depends(require_perm(Permission.USERS_WRITE)),
    auth_repo: AuthRepository = Depends(get_auth_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> UserRead:
    user = auth_repo.get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Utilisateur introuvable.")

    if payload.email and payload.email != user["email"]:
        existing = auth_repo.get_user_by_email(payload.email)
        if existing and int(existing["id"]) != user_id:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email déjà utilisé par un autre compte.")

    auth_repo.update_user(
        user_id=user_id,
        email=payload.email,
        first_name=payload.first_name,
        last_name=payload.last_name,
        is_active=payload.is_active,
        role_id=payload.role_id,
    )

    monitoring_repo.create_audit_log(
        user_id=int(current_admin["id"]),
        action="USER_UPDATE",
        entity_type="USER",
        entity_id=user_id,
        details=f"Mise à jour des informations de l'utilisateur ID {user_id}.")

    updated = auth_repo.get_user_by_id(user_id)
    return UserRead(
        id=int(updated["id"]),
        username=_display_username(updated),
        email=updated["email"],
        first_name=updated.get("first_name"),
        last_name=updated.get("last_name"),
        is_active=bool(updated["is_active"]),
        role_id=int(updated["role_id"]),
        last_login=updated.get("last_login"),
        created_at=updated.get("created_at"),
        updated_at=updated.get("updated_at"),
    )


@router.delete("/users/{user_id}", summary="Supprimer un utilisateur")
def delete_user(
    user_id: int,
    request: Request,
    current_admin: dict[str, Any] = Depends(require_perm(Permission.USERS_WRITE)),
    auth_repo: AuthRepository = Depends(get_auth_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> dict[str, str]:
    if int(current_admin["id"]) == user_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Impossible de supprimer son propre compte.")

    user = auth_repo.get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Utilisateur introuvable.")

    auth_repo.delete_user(user_id)

    monitoring_repo.create_audit_log(
        user_id=int(current_admin["id"]),
        action="USER_DELETE",
        entity_type="USER",
        entity_id=user_id,
        details=f"Suppression du compte utilisateur '{user['email']}'.")

    return {"message": f"Utilisateur {user_id} supprimé avec succès."}


@router.get("/roles", response_model=list[RoleRead], summary="Lister les rôles système")
def list_roles(
    _: dict[str, Any] = Depends(require_perm(Permission.ROLES_READ)),
    auth_repo: AuthRepository = Depends(get_auth_repo),
) -> list[RoleRead]:
    roles = auth_repo.list_roles()
    return [RoleRead(id=int(r["id"]), name=r["name"], description=r.get("description"), created_at=r.get("created_at")) for r in roles]


# ---------------------------------------------------------------------------
# Gestion des Clés API Consommateurs
# ---------------------------------------------------------------------------

@router.get("/api-keys", response_model=list[ApiKeyRead], summary="Lister les clés API du consommateur")
def list_api_keys(
    current_user: dict[str, Any] = Depends(require_perm(Permission.APIKEYS_READ)),
    auth_repo: AuthRepository = Depends(get_auth_repo),
) -> list[ApiKeyRead]:
    consumer_id = auth_repo.get_consumer_id_for_user(int(current_user["id"]))
    if not consumer_id and current_user.get("role_name") != Role.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Aucun profil consommateur rattaché.")

    cid = consumer_id if consumer_id else 1
    keys = auth_repo.list_api_keys_by_consumer(cid)
    return [
        ApiKeyRead(
            id=int(k["id"]),
            consumer_id=int(k["consumer_id"]),
            key_name=k["key_name"],
            api_key=k["api_key"],
            is_active=bool(k["is_active"]),
            expires_at=k.get("expires_at"),
            last_used_at=k.get("last_used_at"),
            created_at=k.get("created_at"),
        )
        for k in keys
    ]


@router.post("/api-keys", response_model=ApiKeyCreatedResponse, status_code=status.HTTP_201_CREATED, summary="Générer une nouvelle clé API")
def create_api_key(
    payload: ApiKeyCreate,
    request: Request,
    current_user: dict[str, Any] = Depends(require_perm(Permission.APIKEYS_WRITE)),
    auth_repo: AuthRepository = Depends(get_auth_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> ApiKeyCreatedResponse:
    # Si non admin, vérifie que le consommateur appartient à l'utilisateur
    if current_user.get("role_name") != Role.ADMIN.value:
        user_cid = auth_repo.get_consumer_id_for_user(int(current_user["id"]))
        if user_cid != payload.consumer_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accès non autorisé à ce profil consommateur.")

    expires_str = to_db_timestamp(payload.expires_at) if payload.expires_at else None
    result = auth_repo.create_api_key(
        consumer_id=payload.consumer_id,
        key_name=payload.key_name,
        expires_at=expires_str,
    )

    monitoring_repo.create_audit_log(
        user_id=int(current_user["id"]),
        action="API_KEY_CREATE",
        entity_type="API_CREDENTIALS",
        entity_id=int(result["id"]),
        details=f"Création de la clé API '{payload.key_name}' pour consommateur {payload.consumer_id}.")

    return ApiKeyCreatedResponse(
        id=int(result["id"]),
        consumer_id=int(result["consumer_id"]),
        key_name=result["key_name"],
        api_key=result["api_key"],
        api_secret=result["api_secret"],
        is_active=bool(result["is_active"]),
        expires_at=result.get("expires_at"),
        created_at=result.get("created_at"),
    )


@router.delete("/api-keys/{key_id}", summary="Révoquer une clé API")
def revoke_api_key(
    key_id: int,
    request: Request,
    current_user: dict[str, Any] = Depends(require_perm(Permission.APIKEYS_WRITE)),
    auth_repo: AuthRepository = Depends(get_auth_repo),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
) -> dict[str, str]:
    key = auth_repo.get_api_key(key_id)
    if not key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clé API introuvable.")

    if current_user.get("role_name") != Role.ADMIN.value:
        user_cid = auth_repo.get_consumer_id_for_user(int(current_user["id"]))
        if user_cid != int(key["consumer_id"]):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accès non autorisé.")

    auth_repo.revoke_api_key(key_id)

    monitoring_repo.create_audit_log(
        user_id=int(current_user["id"]),
        action="API_KEY_REVOKE",
        entity_type="API_CREDENTIALS",
        entity_id=key_id,
        details=f"Révocation de la clé API ID {key_id}.")

    return {"message": f"Clé API {key_id} révoquée avec succès."}


