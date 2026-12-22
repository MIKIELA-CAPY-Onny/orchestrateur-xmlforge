"""
app/services/audit_service.py
=============================
Service d'audit de sécurité et de conformité opérationnelle.
"""

from typing import Any, Optional

from app.core.logging_config import audit_log, get_logger
from app.db.repositories.monitoring_repo import MonitoringRepository
from app.db.xmlforge_client import get_client

logger = get_logger("app.services.audit")


class AuditService:
    """Gestionnaire centralisé des traces d'audit de sécurité."""

    def __init__(self, monitoring_repo: Optional[MonitoringRepository] = None):
        client = get_client()
        self.monitoring_repo = monitoring_repo or MonitoringRepository(client)

    def log_action(
        self,
        action: str,
        resource_type: str,
        resource_id: Optional[int] = None,
        user_id: Optional[int] = None,
        details: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> int:
        """Enregistre un événement d'audit dans la base et dans le journal dédié."""
        audit_log(
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            user_id=user_id,
            details=details,
            ip_address=ip_address,
        )

        return self.monitoring_repo.record_audit_log(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            ip_address=ip_address,
        )


def get_audit_service() -> AuditService:
    return AuditService()