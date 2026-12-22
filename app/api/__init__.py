"""
app/api/__init__.py
===================
Point d'entrée du package API. Exporte le routeur v1 et les dépendances.
"""

from app.api.deps import (
    get_api_key_consumer,
    get_auth_repo,
    get_authenticated_actor,
    get_current_active_user,
    get_current_user,
    get_current_user_optional,
    get_db_client,
    get_execution_repo,
    get_flow_repo,
    get_monitoring_repo,
    get_policy_repo,
    get_registry_repo,
    get_xml_mgmt,
    require_perm,
)
from app.api.v1.router import api_v1_router

__all__ = [
    "api_v1_router",
    "get_db_client",
    "get_auth_repo",
    "get_registry_repo",
    "get_policy_repo",
    "get_flow_repo",
    "get_execution_repo",
    "get_monitoring_repo",
    "get_xml_mgmt",
    "get_current_user",
    "get_current_active_user",
    "get_current_user_optional",
    "require_perm",
    "get_api_key_consumer",
    "get_authenticated_actor",
]
