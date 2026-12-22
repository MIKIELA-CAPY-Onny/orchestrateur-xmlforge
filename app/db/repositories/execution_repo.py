from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from app.core.exceptions import ValidationError
from app.core.security import to_db_timestamp
from app.db.xmlforge_client import XmlForgeClient, get_client, sql_literal

logger = logging.getLogger("app.db.repositories.execution_repo")

REQUEST_COLUMNS = (
    "id, consumer_id, flow_id, protocol, request_payload, response_payload, "
    "http_status_code, status, submitted_at, completed_at"
)
EXEC_COLUMNS = (
    "id, request_id, step_id, instance_id, status, attempt_number, output_payload, "
    "error_message, started_at, finished_at, duration_ms"
)
_ALLOWED_REQUEST_UPDATE = {"response_payload", "http_status_code", "status", "completed_at"}
_ALLOWED_EXEC_UPDATE = {
    "step_id", "instance_id", "status", "attempt_number", "output_payload",
    "error_message", "finished_at", "duration_ms",
}


def _limit_offset(limit: int = 100, offset: int = 0) -> tuple[int, int]:
    if limit < 1 or limit > 1000:
        raise ValidationError("limit doit etre entre 1 et 1000")
    if offset < 0:
        raise ValidationError("offset doit etre positif")
    return int(limit), int(offset)


def _set_clause(fields: dict[str, Any], allowed: set[str]) -> str:
    if not fields:
        raise ValidationError("Aucun champ a mettre a jour")
    parts: list[str] = []
    for key, value in fields.items():
        if key not in allowed:
            raise ValidationError(f"Champ non modifiable : {key}")
        if isinstance(value, datetime):
            parts.append(f"{key} = {sql_literal(to_db_timestamp(value))}")
        else:
            parts.append(f"{key} = {sql_literal(value)}")
    return ", ".join(parts)


class ExecutionRepository:
    def __init__(self, client: XmlForgeClient | None = None) -> None:
        self.client = client or get_client()

    def get_request_by_id(self, request_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {REQUEST_COLUMNS} FROM consumer_requests WHERE id = {int(request_id)} LIMIT 1;"
        )

    def list_requests(
        self,
        limit: int = 100,
        offset: int = 0,
        consumer_id: int | None = None,
        flow_id: int | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        limit, offset = _limit_offset(limit, offset)
        filters: list[str] = []
        if consumer_id is not None:
            filters.append(f"consumer_id = {int(consumer_id)}")
        if flow_id is not None:
            filters.append(f"flow_id = {int(flow_id)}")
        if status:
            filters.append(f"status = {sql_literal(status.strip().upper())}")
        where = f" WHERE {' AND '.join(filters)}" if filters else ""
        return self.client.fetch_all(
            f"SELECT {REQUEST_COLUMNS} FROM consumer_requests{where} "
            f"ORDER BY id DESC LIMIT {limit} OFFSET {offset};"
        )

    def count_requests(
        self,
        consumer_id: int | None = None,
        flow_id: int | None = None,
        status: str | None = None,
    ) -> int:
        filters: list[str] = []
        if consumer_id is not None:
            filters.append(f"consumer_id = {int(consumer_id)}")
        if flow_id is not None:
            filters.append(f"flow_id = {int(flow_id)}")
        if status:
            filters.append(f"status = {sql_literal(status.strip().upper())}")
        where = " AND ".join(filters) if filters else None
        return self.client.count("consumer_requests", where)

    def create_request(
        self,
        consumer_id: int | None,
        flow_id: int | None,
        protocol: str = "REST",
        request_payload: str | None = None,
        status: str = "PENDING",
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO consumer_requests (consumer_id, flow_id, protocol, request_payload, status) VALUES "
            f"({sql_literal(consumer_id)}, {sql_literal(flow_id)}, {sql_literal(protocol.strip().upper())}, "
            f"{sql_literal(request_payload)}, {sql_literal(status.strip().upper())});"
        )
        return self.client.insert_and_get_row(insert, None)

    def update_request(self, request_id: int, fields: dict[str, Any]) -> int:
        return self.client.update(
            f"UPDATE consumer_requests SET {_set_clause(fields, _ALLOWED_REQUEST_UPDATE)} "
            f"WHERE id = {int(request_id)};"
        )

    def delete_request(self, request_id: int) -> int:
        return self.client.delete(f"DELETE FROM consumer_requests WHERE id = {int(request_id)};")

    def get_execution_by_id(self, execution_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {EXEC_COLUMNS} FROM request_executions WHERE id = {int(execution_id)} LIMIT 1;"
        )

    def list_executions_for_request(self, request_id: int) -> list[dict[str, Any]]:
        return self.client.fetch_all(
            f"SELECT {EXEC_COLUMNS} FROM request_executions WHERE request_id = {int(request_id)} "
            "ORDER BY id ASC LIMIT 500;"
        )

    def create_execution(
        self,
        request_id: int,
        step_id: int | None,
        instance_id: int | None,
        status: str = "PENDING",
        attempt_number: int = 1,
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO request_executions (request_id, step_id, instance_id, status, attempt_number) VALUES "
            f"({int(request_id)}, {sql_literal(step_id)}, {sql_literal(instance_id)}, "
            f"{sql_literal(status.strip().upper())}, {int(attempt_number)});"
        )
        return self.client.insert_and_get_row(insert, None)

    def update_execution(self, execution_id: int, fields: dict[str, Any]) -> int:
        return self.client.update(
            f"UPDATE request_executions SET {_set_clause(fields, _ALLOWED_EXEC_UPDATE)} "
            f"WHERE id = {int(execution_id)};"
        )

    def delete_executions_for_request(self, request_id: int) -> int:
        return self.client.delete(
            f"DELETE FROM request_executions WHERE request_id = {int(request_id)};"
        )