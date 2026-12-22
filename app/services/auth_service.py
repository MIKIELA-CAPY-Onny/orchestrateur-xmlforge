"""
app/services/auth_service.py
============================
Service métier d'authentification, de gestion des utilisateurs,
des sessions et des clés API.
"""

from typing import Any, Optional

from app.core.exceptions import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from app.core.logging_config import get_logger
from app.core.permissions import Role
from app.core.security import (
    hash_password,
    sign_session_token,
    to_db_timestamp,
    validate_password_policy,
    verify_password,
)
from app.db.repositories.auth_repo import AuthRepository
from app.db.repositories.monitoring_repo import MonitoringRepository
from app.db.xmlforge_client import get_client

logger = get_logger("app.services.auth")


class AuthService:
    """Service d'authentification et d'administration des accès."""

    def __init__(
        self,
        auth_repo: Optional[AuthRepository] = None,
        monitoring_repo: Optional[MonitoringRepository] = None,
    ):
        client = get_client()
        self.auth_repo = auth_repo or AuthRepository(client)
        self.monitoring_repo = monitoring_repo or MonitoringRepository(client)

    def authenticate_user(
        self,
        username_or_email: str,
        password: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> dict[str, Any]:
        """Authentifie un utilisateur et initialise une session signée."""
        user = self.auth_repo.get_user_by_username_or_email(username_or_email)
        if not user:
            raise AuthenticationError("Identifiants d'accès incorrects.")

        if not user.get("is_active"):
            raise PermissionDeniedError("Ce compte utilisateur est désactivé.")

        if not verify_password(password, user["password_hash"]):
            self.monitoring_repo.record_audit_log(
                user_id=int(user["id"]),
                action="LOGIN_FAILED",
                resource_type="USER",
                resource_id=int(user["id"]),
                details="Échec de mot de passe.",
                ip_address=ip_address,
            )
            raise AuthenticationError("Identifiants d'accès incorrects.")

        raw_token, expires_at = self.auth_repo.create_session(
            user_id=int(user["id"]),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.auth_repo.update_last_login(int(user["id"]))
        signed_token = sign_session_token(raw_token)

        role = self.auth_repo.get_role_by_id(int(user["role_id"]))
        role_name = role["name"] if role else Role.CONSUMER.value

        self.monitoring_repo.record_audit_log(
            user_id=int(user["id"]),
            action="LOGIN_SUCCESS",
            resource_type="USER",
            resource_id=int(user["id"]),
            details=f"Connexion réussie depuis {ip_address}.",
            ip_address=ip_address,
        )

        return {
            "token": signed_token,
            "raw_token": raw_token,
            "expires_at": expires_at,
            "user": {
                "id": int(user["id"]),
                "username": str(user.get("username") or user.get("email") or "user").split("@")[0],
                "email": user["email"],
                "role_id": int(user["role_id"]),
                "role_name": role_name,
                "first_name": user.get("first_name"),
                "last_name": user.get("last_name"),
            },
        }

    def register_user(
        self,
        username: str,
        email: str,
        password: str,
        role_id: int,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        admin_user_id: Optional[int] = None,
    ) -> int:
        """Enregistre un nouvel utilisateur après validation des règles de sécurité."""
        valid, msg = validate_password_policy(password)
        if not valid:
            raise ValidationError(msg)

        if self.auth_repo.get_user_by_username(username):
            raise ConflictError(f"Le nom d'utilisateur '{username}' est déjà pris.")

        if self.auth_repo.get_user_by_email(email):
            raise ConflictError(f"L'adresse email '{email}' est déjà enregistrée.")

        if not self.auth_repo.get_role_by_id(role_id):
            raise NotFoundError(f"Rôle ID {role_id} inexistant.")

        pw_hash = hash_password(password)
        user_id = self.auth_repo.create_user(
            username=username,
            email=email,
            password_hash=pw_hash,
            role_id=role_id,
            first_name=first_name,
            last_name=last_name,
            is_active=True,
        )

        if admin_user_id:
            self.monitoring_repo.record_audit_log(
                user_id=admin_user_id,
                action="USER_CREATE",
                resource_type="USER",
                resource_id=user_id,
                details=f"Création du compte '{username}' (Rôle: {role_id}).",
            )

        return user_id

    def change_password(self, user_id: int, current_pw: str, new_pw: str) -> None:
        """Modifie le mot de passe d'un utilisateur après vérification de l'ancien."""
        user = self.auth_repo.get_user_by_id(user_id)
        if not user or not verify_password(current_pw, user["password_hash"]):
            raise ValidationError("Le mot de passe actuel est incorrect.")

        valid, msg = validate_password_policy(new_pw)
        if not valid:
            raise ValidationError(msg)

        new_hash = hash_password(new_pw)
        self.auth_repo.update_password(user_id, new_hash)

        self.monitoring_repo.record_audit_log(
            user_id=user_id,
            action="PASSWORD_CHANGE",
            resource_type="USER",
            resource_id=user_id,
            details="Modification réussie du mot de passe.",
        )


def get_auth_service() -> AuthService:
    return AuthService()