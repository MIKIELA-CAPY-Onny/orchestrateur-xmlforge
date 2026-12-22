"""
app/core/permissions.py
=======================
Modèle RBAC : rôles système, permissions fines et matrice d'association.
"""

from enum import Enum


class Role(str, Enum):
    """Rôles système de la plateforme d'orchestration."""

    ADMIN = "ADMIN"
    PROVIDER = "PROVIDER"
    CONSUMER = "CONSUMER"
    SUPERVISOR = "SUPERVISOR"


class Permission(str, Enum):
    """Permissions fines contrôlées par la dépendance require_perm."""

    # Utilisateurs & rôles
    USERS_READ = "USERS_READ"
    USERS_WRITE = "USERS_WRITE"
    ROLES_READ = "ROLES_READ"

    # Registre des services
    SERVICES_READ = "SERVICES_READ"
    SERVICES_WRITE = "SERVICES_WRITE"
    INSTANCES_WRITE = "INSTANCES_WRITE"
    ENDPOINTS_WRITE = "ENDPOINTS_WRITE"
    WSDL_WRITE = "WSDL_WRITE"

    # Politiques d'infrastructure
    POLICIES_WRITE = "POLICIES_WRITE"
    CONFIGURATIONS_READ = "CONFIGURATIONS_READ"
    CONFIGURATIONS_WRITE = "CONFIGURATIONS_WRITE"

    # Flux d'orchestration
    FLOWS_WRITE = "FLOWS_WRITE"

    # Exécutions
    EXECUTIONS_SUBMIT = "EXECUTIONS_SUBMIT"
    EXECUTIONS_READ = "EXECUTIONS_READ"

    # Supervision & journaux
    MONITORING_READ = "MONITORING_READ"
    LOGS_READ = "LOGS_READ"
    ERRORS_READ = "ERRORS_READ"
    AUDIT_READ = "AUDIT_READ"

    # Clés API
    APIKEYS_READ = "APIKEYS_READ"
    APIKEYS_WRITE = "APIKEYS_WRITE"


# ---------------------------------------------------------------------------
# Matrice Rôle -> Permissions
# ---------------------------------------------------------------------------

_ROLE_PERMISSIONS: dict[Role, set[Permission]] = {
    Role.ADMIN: set(Permission),  # L'administrateur dispose de toutes les permissions
    Role.PROVIDER: {
        Permission.SERVICES_READ,
        Permission.SERVICES_WRITE,
        Permission.INSTANCES_WRITE,
        Permission.ENDPOINTS_WRITE,
        Permission.WSDL_WRITE,
        Permission.POLICIES_WRITE,
        Permission.CONFIGURATIONS_READ,
        Permission.CONFIGURATIONS_WRITE,
        Permission.MONITORING_READ,
    },
    Role.CONSUMER: {
        Permission.SERVICES_READ,
        Permission.EXECUTIONS_SUBMIT,
        Permission.EXECUTIONS_READ,
        Permission.APIKEYS_READ,
        Permission.APIKEYS_WRITE,
    },
    Role.SUPERVISOR: {
        Permission.USERS_READ,
        Permission.ROLES_READ,
        Permission.SERVICES_READ,
        Permission.EXECUTIONS_READ,
        Permission.MONITORING_READ,
        Permission.LOGS_READ,
        Permission.ERRORS_READ,
        Permission.AUDIT_READ,
        Permission.CONFIGURATIONS_READ,
    },
}


# ---------------------------------------------------------------------------
# Fonctions d'évaluation
# ---------------------------------------------------------------------------

def role_has_permission(role: Role, permission: Permission) -> bool:
    """Indique si un rôle donné dispose d'une permission précise."""
    return permission in _ROLE_PERMISSIONS.get(role, set())


def permissions_for_role(role_name: str | Role) -> list[Permission]:
    """
    Restitue la liste ordonnée des permissions d'un rôle.
    Accepte le nom textuel du rôle (ex. 'ADMIN') ou l'enum Role.
    """
    if isinstance(role_name, Role):
        role = role_name
    else:
        try:
            role = Role(str(role_name).upper())
        except ValueError:
            return []
    return sorted(_ROLE_PERMISSIONS.get(role, set()), key=lambda p: p.value)
