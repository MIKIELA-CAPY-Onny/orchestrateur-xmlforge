from __future__ import annotations

import logging
from typing import Any

from app.core.exceptions import ValidationError
from app.db.xmlforge_client import XmlForgeClient, get_client, sql_literal

logger = logging.getLogger("app.db.repositories.flow_repo")

FLOW_COLUMNS = "id, name, description, protocol, created_by, is_active, created_at"
STEP_COLUMNS = (
    "id, flow_id, step_order, microservice_id, operation_name, execution_mode, "
    "depends_on_step_id, timeout_ms, is_active"
)
_ALLOWED_FLOW_UPDATE = {"name", "description", "protocol", "created_by", "is_active"}
_ALLOWED_STEP_UPDATE = {
    "step_order", "microservice_id", "operation_name", "execution_mode",
    "depends_on_step_id", "timeout_ms", "is_active",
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
        parts.append(f"{key} = {sql_literal(value)}")
    return ", ".join(parts)


class FlowRepository:
    def __init__(self, client: XmlForgeClient | None = None) -> None:
        self.client = client or get_client()

    def get_flow_by_id(self, flow_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {FLOW_COLUMNS} FROM orchestration_flows WHERE id = {int(flow_id)} LIMIT 1;"
        )

    def get_flow_by_name(self, name: str) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {FLOW_COLUMNS} FROM orchestration_flows WHERE name = {sql_literal(name.strip())} LIMIT 1;"
        )

    def list_flows(
        self,
        limit: int = 100,
        offset: int = 0,
        is_active: bool | None = None,
        search: str | None = None,
    ) -> list[dict[str, Any]]:
        limit, offset = _limit_offset(limit, offset)
        filters: list[str] = []
        if is_active is not None:
            filters.append(f"is_active = {sql_literal(bool(is_active))}")
        if search and search.strip():
            pattern = sql_literal(f"%{search.strip()}%")
            filters.append(f"(name LIKE {pattern} OR description LIKE {pattern})")
        where = f" WHERE {' AND '.join(filters)}" if filters else ""
        return self.client.fetch_all(
            f"SELECT {FLOW_COLUMNS} FROM orchestration_flows{where} ORDER BY id ASC LIMIT {limit} OFFSET {offset};"
        )

    def count_flows(self, is_active: bool | None = None) -> int:
        where = f"is_active = {sql_literal(bool(is_active))}" if is_active is not None else None
        return self.client.count("orchestration_flows", where)

    def create_flow(
        self,
        name: str,
        description: str | None = None,
        protocol: str = "REST",
        created_by: int | None = None,
        is_active: bool = True,
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO orchestration_flows (name, description, protocol, created_by, is_active) VALUES "
            f"({sql_literal(name.strip())}, {sql_literal(description)}, "
            f"{sql_literal(protocol.strip().upper())}, {sql_literal(created_by)}, "
            f"{sql_literal(bool(is_active))});"
        )
        fallback = (
            f"SELECT {FLOW_COLUMNS} FROM orchestration_flows WHERE name = {sql_literal(name.strip())} LIMIT 1;"
        )
        return self.client.insert_and_get_row(insert, fallback)

    def update_flow(self, flow_id: int, fields: dict[str, Any]) -> int:
        return self.client.update(
            f"UPDATE orchestration_flows SET {_set_clause(fields, _ALLOWED_FLOW_UPDATE)} "
            f"WHERE id = {int(flow_id)};"
        )

    def delete_flow(self, flow_id: int) -> int:
        return self.client.delete(f"DELETE FROM orchestration_flows WHERE id = {int(flow_id)};")

    def get_step_by_id(self, step_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {STEP_COLUMNS} FROM flow_steps WHERE id = {int(step_id)} LIMIT 1;"
        )

    def list_steps_for_flow(self, flow_id: int, only_active: bool = False) -> list[dict[str, Any]]:
        where = f"flow_id = {int(flow_id)}"
        if only_active:
            where += " AND is_active = TRUE"
        return self.client.fetch_all(
            f"SELECT {STEP_COLUMNS} FROM flow_steps WHERE {where} ORDER BY step_order ASC LIMIT 200;"
        )

    def list_steps_with_services(self, flow_id: int) -> list[dict[str, Any]]:
        return self.client.fetch_all(
            "SELECT s.id, s.flow_id, s.step_order, s.microservice_id, s.operation_name, "
            "s.execution_mode, s.depends_on_step_id, s.timeout_ms, s.is_active, "
            "m.name AS service_name, m.protocol AS service_protocol "
            "FROM flow_steps s INNER JOIN microservices m ON s.microservice_id = m.id "
            f"WHERE s.flow_id = {int(flow_id)} ORDER BY s.step_order ASC LIMIT 200;"
        )

    def create_step(
        self,
        flow_id: int,
        step_order: int,
        microservice_id: int,
        operation_name: str | None = None,
        execution_mode: str = "SEQUENTIAL",
        depends_on_step_id: int | None = None,
        timeout_ms: int = 15000,
        is_active: bool = True,
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO flow_steps (flow_id, step_order, microservice_id, operation_name, execution_mode, "
            "depends_on_step_id, timeout_ms, is_active) VALUES "
            f"({int(flow_id)}, {int(step_order)}, {int(microservice_id)}, {sql_literal(operation_name)}, "
            f"{sql_literal(execution_mode.strip().upper())}, {sql_literal(depends_on_step_id)}, "
            f"{int(timeout_ms)}, {sql_literal(bool(is_active))});"
        )
        return self.client.insert_and_get_row(insert, None)

    def update_step(self, step_id: int, fields: dict[str, Any]) -> int:
        return self.client.update(
            f"UPDATE flow_steps SET {_set_clause(fields, _ALLOWED_STEP_UPDATE)} WHERE id = {int(step_id)};"
        )

    def delete_step(self, step_id: int) -> int:
        return self.client.delete(f"DELETE FROM flow_steps WHERE id = {int(step_id)};")

    def delete_steps_for_flow(self, flow_id: int) -> int:
        return self.client.delete(f"DELETE FROM flow_steps WHERE flow_id = {int(flow_id)};")

    def max_step_order(self, flow_id: int) -> int | None:
        row = self.client.fetch_one(
            "SELECT MAX(step_order) AS max_order FROM flow_steps "
            f"WHERE flow_id = {int(flow_id)} LIMIT 1;"
        )
        if not row:
            return None
        value = row.get("max_order")
        if value is None:
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None