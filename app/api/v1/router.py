"""
app/api/v1/router.py
====================
Routeur principal de l'API v1 regroupant tous les modules fonctionnels.
"""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.executions import router as executions_router
from app.api.v1.flows import router as flows_router
from app.api.v1.monitoring import router as monitoring_router
from app.api.v1.policies import router as policies_router
from app.api.v1.registry import router as registry_router

api_v1_router = APIRouter(prefix="/v1")

api_v1_router.include_router(auth_router)
api_v1_router.include_router(registry_router)
api_v1_router.include_router(policies_router)
api_v1_router.include_router(flows_router)
api_v1_router.include_router(executions_router)
api_v1_router.include_router(monitoring_router)