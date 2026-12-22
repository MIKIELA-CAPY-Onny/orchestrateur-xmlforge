"""
app/web/routes.py
=================
Routeur des pages Web HTML (Jinja2) de la plateforme d'orchestration.
"""

from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.api.deps import (
    get_auth_repo,
    get_current_user_optional,
    get_execution_repo,
    get_flow_repo,
    get_monitoring_repo,
    get_policy_repo,
    get_registry_repo,
)
from app.core.config import get_settings
from app.core.permissions import Role
from app.db.repositories.auth_repo import AuthRepository
from app.db.repositories.execution_repo import ExecutionRepository
from app.db.repositories.flow_repo import FlowRepository
from app.db.repositories.monitoring_repo import MonitoringRepository
from app.db.repositories.policy_repo import PolicyRepository
from app.db.repositories.registry_repo import RegistryRepository

settings = get_settings()
templates_dir = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(templates_dir))

web_router = APIRouter(include_in_schema=False)


# ---------------------------------------------------------------------------
# Accueil & Authentification
# ---------------------------------------------------------------------------

@web_router.get("/", response_class=HTMLResponse)
def index_redirect(user: Optional[dict[str, Any]] = Depends(get_current_user_optional)):
    if user:
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_302_FOUND)
    return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)


@web_router.get("/login", response_class=HTMLResponse)
def login_page(
    request: Request,
    user: Optional[dict[str, Any]] = Depends(get_current_user_optional),
):
    if user:
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse(
        request,
        "login.html",
        {"request": request, "app_name": settings.APP_NAME},
    )


@web_router.get("/logout")
def logout_page(
    response: Response,
    user: Optional[dict[str, Any]] = Depends(get_current_user_optional),
    auth_repo: AuthRepository = Depends(get_auth_repo),
):
    if user and user.get("session_token"):
        auth_repo.delete_session(user["session_token"])
    res = RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    res.delete_cookie(key=settings.SESSION_COOKIE_NAME)
    return res


# ---------------------------------------------------------------------------
# Tableau de Bord
# ---------------------------------------------------------------------------

@web_router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(
    request: Request,
    user: Optional[dict[str, Any]] = Depends(get_current_user_optional),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
    execution_repo: ExecutionRepository = Depends(get_execution_repo),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
    flow_repo: FlowRepository = Depends(get_flow_repo),
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)

    stats = monitoring_repo.get_platform_stats()
    recent_execs = execution_repo.list_requests(limit=10)
    services = registry_repo.list_microservices(limit=5)
    flows = flow_repo.list_flows(limit=5)

    return templates.TemplateResponse(
        request,
        "dashboard.html",
        context={
            "request": request,
            "user": user,
            "stats": stats,
            "recent_executions": recent_execs,
            "services": services,
            "flows": flows,
            "page_title": "Tableau de Bord",
        },
    )


# ---------------------------------------------------------------------------
# Espace Administration
# ---------------------------------------------------------------------------

@web_router.get("/admin/users", response_class=HTMLResponse)
def admin_users_page(
    request: Request,
    user: Optional[dict[str, Any]] = Depends(get_current_user_optional),
    auth_repo: AuthRepository = Depends(get_auth_repo),
):
    if not user or user.get("role_name") != Role.ADMIN.value:
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_302_FOUND)

    users_list = auth_repo.list_users(limit=100)
    roles_list = auth_repo.list_roles()

    return templates.TemplateResponse(
        request,
        "admin/users.html",
        context={
            "request": request,
            "user": user,
            "users": users_list,
            "roles": roles_list,
            "page_title": "Gestion des Utilisateurs",
        },
    )


@web_router.get("/admin/policies", response_class=HTMLResponse)
def admin_policies_page(
    request: Request,
    user: Optional[dict[str, Any]] = Depends(get_current_user_optional),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
    policy_repo: PolicyRepository = Depends(get_policy_repo),
):
    if not user or user.get("role_name") not in (Role.ADMIN.value, Role.SUPERVISOR.value):
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_302_FOUND)

    services = registry_repo.list_microservices()
    return templates.TemplateResponse(
        request,
        "admin/policies.html",
        context={
            "request": request,
            "user": user,
            "services": services,
            "page_title": "Politiques de Routage & Load Balancing",
        },
    )


@web_router.get("/admin/logs", response_class=HTMLResponse)
def admin_logs_page(
    request: Request,
    user: Optional[dict[str, Any]] = Depends(get_current_user_optional),
    monitoring_repo: MonitoringRepository = Depends(get_monitoring_repo),
):
    if not user or user.get("role_name") not in (Role.ADMIN.value, Role.SUPERVISOR.value):
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_302_FOUND)

    exec_logs = monitoring_repo.list_logs(limit=50)
    error_logs = monitoring_repo.list_errors(limit=50)
    audit_logs = monitoring_repo.list_audit_logs(limit=50)

    return templates.TemplateResponse(
        request,
        "admin/logs.html",
        context={
            "request": request,
            "user": user,
            "exec_logs": exec_logs,
            "error_logs": error_logs,
            "audit_logs": audit_logs,
            "page_title": "Journaux & Traces d'Audit",
        },
    )


# ---------------------------------------------------------------------------
# Espace Fournisseur (Provider)
# ---------------------------------------------------------------------------

@web_router.get("/provider/services", response_class=HTMLResponse)
def provider_services_page(
    request: Request,
    user: Optional[dict[str, Any]] = Depends(get_current_user_optional),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
    auth_repo: AuthRepository = Depends(get_auth_repo),
):
    if not user or user.get("role_name") not in (Role.ADMIN.value, Role.PROVIDER.value):
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_302_FOUND)

    provider_id = auth_repo.get_provider_id_for_user(int(user["id"])) if user.get("role_name") != Role.ADMIN.value else None
    services = registry_repo.list_microservices(provider_id=provider_id)
    categories = registry_repo.list_categories()

    return templates.TemplateResponse(
        request,
        "provider/services.html",
        context={
            "request": request,
            "user": user,
            "services": services,
            "categories": categories,
            "page_title": "Registre des Microservices",
        },
    )


@web_router.get("/provider/instances", response_class=HTMLResponse)
def provider_instances_page(
    request: Request,
    user: Optional[dict[str, Any]] = Depends(get_current_user_optional),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
):
    if not user or user.get("role_name") not in (Role.ADMIN.value, Role.PROVIDER.value):
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_302_FOUND)

    services = registry_repo.list_microservices()
    return templates.TemplateResponse(
        request,
        "provider/instances.html",
        context={
            "request": request,
            "user": user,
            "services": services,
            "page_title": "Instances Réseau",
        },
    )


@web_router.get("/provider/wsdl", response_class=HTMLResponse)
def provider_wsdl_page(
    request: Request,
    user: Optional[dict[str, Any]] = Depends(get_current_user_optional),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
):
    if not user or user.get("role_name") not in (Role.ADMIN.value, Role.PROVIDER.value):
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_302_FOUND)

    soap_services = [s for s in registry_repo.list_microservices() if s.get("service_type") == "SOAP"]
    return templates.TemplateResponse(
        request,
        "provider/wsdl.html",
        context={
            "request": request,
            "user": user,
            "soap_services": soap_services,
            "page_title": "Gestionnaire WSDL & SOAP",
        },
    )


# ---------------------------------------------------------------------------
# Espace Consommateur (Consumer)
# ---------------------------------------------------------------------------

@web_router.get("/consumer/catalog", response_class=HTMLResponse)
def consumer_catalog_page(
    request: Request,
    user: Optional[dict[str, Any]] = Depends(get_current_user_optional),
    flow_repo: FlowRepository = Depends(get_flow_repo),
    registry_repo: RegistryRepository = Depends(get_registry_repo),
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)

    flows = flow_repo.list_flows(is_active=True)
    services = registry_repo.list_microservices(status="ACTIVE")

    return templates.TemplateResponse(
        request,
        "consumer/catalog.html",
        context={
            "request": request,
            "user": user,
            "flows": flows,
            "services": services,
            "page_title": "Catalogue des Services & Flux",
        },
    )


@web_router.get("/consumer/execute", response_class=HTMLResponse)
def consumer_execute_page(
    request: Request,
    user: Optional[dict[str, Any]] = Depends(get_current_user_optional),
    flow_repo: FlowRepository = Depends(get_flow_repo),
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)

    flows = flow_repo.list_flows(is_active=True)
    return templates.TemplateResponse(
        request,
        "consumer/execute.html",
        context={
            "request": request,
            "user": user,
            "flows": flows,
            "page_title": "Console d'Exécution",
        },
    )


@web_router.get("/consumer/history", response_class=HTMLResponse)
def consumer_history_page(
    request: Request,
    user: Optional[dict[str, Any]] = Depends(get_current_user_optional),
    execution_repo: ExecutionRepository = Depends(get_execution_repo),
    auth_repo: AuthRepository = Depends(get_auth_repo),
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)

    consumer_id = auth_repo.get_consumer_id_for_user(int(user["id"])) if user.get("role_name") == Role.CONSUMER.value else None
    requests_list = execution_repo.list_requests(consumer_id=consumer_id, limit=50)

    return templates.TemplateResponse(
        request,
        "consumer/history.html",
        context={
            "request": request,
            "user": user,
            "requests": requests_list,
            "page_title": "Historique des Exécutions",
        },
    )