from __future__ import annotations

import logging
from typing import Any

from app.core.exceptions import ValidationError
from app.db.xmlforge_client import XmlForgeClient, get_client, sql_literal

logger = logging.getLogger("app.db.repositories.monitoring_repo")

HEALTH_COLUMNS = "id, instance_id, status, response_time_ms, message, checked_at"
EVENT_COLUMNS = "id, microservice_id, event_type, severity, message, created_at"
EXELOG_COLUMNS = "id, request_id, log_level, message, details, created_at"
ERROR_COLUMNS = "id, request_id, error_code, error_message, stack_trace, created_at"
AUDIT_COLUMNS = "id, user_id, action, entity_type, entity_id, details, created_at"


def _limit_offset(limit: int = 100, offset: int = 0) -> tuple[int, int]:
    if limit < 1 or limit > 1000:
        raise ValidationError("limit doit etre entre 1 et 1000")
    if offset < 0:
        raise ValidationError("offset doit etre positif")
    return int(limit), int(offset)


class MonitoringRepository:
    def __init__(self, client: XmlForgeClient | None = None) -> None:
        self.client = client or get_client()

    def create_health_check(
        self,
        instance_id: int,
        status: str,
        response_time_ms: int | None = None,
        message: str | None = None,
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO health_checks (instance_id, status, response_time_ms, message) VALUES "
            f"({int(instance_id)}, {sql_literal(status.strip().upper())}, "
            f"{sql_literal(response_time_ms)}, {sql_literal(message)});"
        )
        return self.client.insert_and_get_row(insert, None)

    def list_health_checks_for_instance(self, instance_id: int, limit: int = 50) -> list[dict[str, Any]]:
        limit, _ = _limit_offset(limit, 0)
        return self.client.fetch_all(
            f"SELECT {HEALTH_COLUMNS} FROM health_checks WHERE instance_id = {int(instance_id)} "
            f"ORDER BY id DESC LIMIT {limit};"
        )

    def list_recent_health_checks(
        self, limit: int = 100, offset: int = 0, status: str | None = None
    ) -> list[dict[str, Any]]:
        limit, offset = _limit_offset(limit, offset)
        where = f" WHERE status = {sql_literal(status.strip().upper())}" if status else ""
        return self.client.fetch_all(
            f"SELECT {HEALTH_COLUMNS} FROM health_checks{where} ORDER BY id DESC LIMIT {limit} OFFSET {offset};"
        )

    def get_latest_health_for_instance(self, instance_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {HEALTH_COLUMNS} FROM health_checks WHERE instance_id = {int(instance_id)} "
            "ORDER BY id DESC LIMIT 1;"
        )

    def create_event(
        self, microservice_id: int, event_type: str, severity: str = "INFO", message: str | None = None
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO monitoring_events (microservice_id, event_type, severity, message) VALUES "
            f"({int(microservice_id)}, {sql_literal(event_type.strip().upper())}, "
            f"{sql_literal(severity.strip().upper())}, {sql_literal(message)});"
        )
        return self.client.insert_and_get_row(insert, None)

    def list_events(
        self,
        limit: int = 100,
        offset: int = 0,
        microservice_id: int | None = None,
        severity: str | None = None,
        event_type: str | None = None,
    ) -> list[dict[str, Any]]:
        limit, offset = _limit_offset(limit, offset)
        filters: list[str] = []
        if microservice_id is not None:
            filters.append(f"microservice_id = {int(microservice_id)}")
        if severity:
            filters.append(f"severity = {sql_literal(severity.strip().upper())}")
        if event_type:
            filters.append(f"event_type = {sql_literal(event_type.strip().upper())}")
        where = f" WHERE {' AND '.join(filters)}" if filters else ""
        return self.client.fetch_all(
            f"SELECT {EVENT_COLUMNS} FROM monitoring_events{where} "
            f"ORDER BY id DESC LIMIT {limit} OFFSET {offset};"
        )

    def count_events(
        self, microservice_id: int | None = None, severity: str | None = None
    ) -> int:
        filters: list[str] = []
        if microservice_id is not None:
            filters.append(f"microservice_id = {int(microservice_id)}")
        if severity:
            filters.append(f"severity = {sql_literal(severity.strip().upper())}")
        where = " AND ".join(filters) if filters else None
        return self.client.count("monitoring_events", where)

    def create_execution_log(
        self, request_id: int, log_level: str = "INFO", message: str | None = None, details: str | None = None
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO execution_logs (request_id, log_level, message, details) VALUES "
            f"({int(request_id)}, {sql_literal(log_level.strip().upper())}, "
            f"{sql_literal(message)}, {sql_literal(details)});"
        )
        return self.client.insert_and_get_row(insert, None)

    def list_logs_for_request(self, request_id: int, limit: int = 200) -> list[dict[str, Any]]:
        limit, _ = _limit_offset(limit, 0)
        return self.client.fetch_all(
            f"SELECT {EXELOG_COLUMNS} FROM execution_logs WHERE request_id = {int(request_id)} "
            f"ORDER BY id ASC LIMIT {limit};"
        )

    def list_logs(
        self, limit: int = 100, offset: int = 0, log_level: str | None = None
    ) -> list[dict[str, Any]]:
        limit, offset = _limit_offset(limit, offset)
        where = f" WHERE log_level = {sql_literal(log_level.strip().upper())}" if log_level else ""
        return self.client.fetch_all(
            f"SELECT {EXELOG_COLUMNS} FROM execution_logs{where} ORDER BY id DESC LIMIT {limit} OFFSET {offset};"
        )

    def create_error_log(
        self,
        request_id: int,
        error_code: str | None,
        error_message: str | None,
        stack_trace: str | None = None,
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO error_logs (request_id, error_code, error_message, stack_trace) VALUES "
            f"({int(request_id)}, {sql_literal(error_code)}, {sql_literal(error_message)}, "
            f"{sql_literal(stack_trace)});"
        )
        return self.client.insert_and_get_row(insert, None)

    def list_errors_for_request(self, request_id: int) -> list[dict[str, Any]]:
        return self.client.fetch_all(
            f"SELECT {ERROR_COLUMNS} FROM error_logs WHERE request_id = {int(request_id)} "
            "ORDER BY id ASC LIMIT 200;"
        )

    def list_errors(self, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        limit, offset = _limit_offset(limit, offset)
        return self.client.fetch_all(
            f"SELECT {ERROR_COLUMNS} FROM error_logs ORDER BY id DESC LIMIT {limit} OFFSET {offset};"
        )

    def create_audit_log(
        self,
        user_id: int | None,
        action: str,
        entity_type: str | None = None,
        entity_id: int | None = None,
        details: str | None = None,
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO audit_logs (user_id, action, entity_type, entity_id, details) VALUES "
            f"({sql_literal(user_id)}, {sql_literal(action.strip())}, {sql_literal(entity_type)}, "
            f"{sql_literal(entity_id)}, {sql_literal(details)});"
        )
        return self.client.insert_and_get_row(insert, None)

    def list_audit_logs(
        self,
        limit: int = 100,
        offset: int = 0,
        user_id: int | None = None,
        action: str | None = None,
        entity_type: str | None = None,
    ) -> list[dict[str, Any]]:
        limit, offset = _limit_offset(limit, offset)
        filters: list[str] = []
        if user_id is not None:
            filters.append(f"user_id = {int(user_id)}")
        if action:
            filters.append(f"action = {sql_literal(action.strip())}")
        if entity_type:
            filters.append(f"entity_type = {sql_literal(entity_type.strip())}")
        where = f" WHERE {' AND '.join(filters)}" if filters else ""
        return self.client.fetch_all(
            f"SELECT {AUDIT_COLUMNS} FROM audit_logs{where} ORDER BY id DESC LIMIT {limit} OFFSET {offset};"
        )

    def count_audit_logs(self, user_id: int | None = None) -> int:
        where = f"user_id = {int(user_id)}" if user_id is not None else None
        return self.client.count("audit_logs", where)

    def get_platform_stats(self) -> dict[str, int]:
        """Statistiques aggrégées pour la supervision et le tableau de bord."""
        return {
            "total_services": self.client.count("microservices"),
            "total_instances": self.client.count("service_instances"),
            "instances_up": self.client.count("service_instances", "status = 'UP'"),
            "instances_down": self.client.count("service_instances", "status <> 'UP'"),
            "total_flows": self.client.count("orchestration_flows"),
        }