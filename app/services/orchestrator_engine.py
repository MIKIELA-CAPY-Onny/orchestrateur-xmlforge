"""
app/services/orchestrator_engine.py
===================================
Module de compatibilité : le moteur d'orchestration vit désormais dans
app/services/orchestrator_service.py. Ce fichier réexporte tout afin de
préserver les imports historiques (orchestrator_engine.OrchestratorService).
"""

from app.services.orchestrator_service import (  # noqa: F401
    OrchestratorService,
    get_orchestrator_service,
)

__all__ = ["OrchestratorService", "get_orchestrator_service"]
