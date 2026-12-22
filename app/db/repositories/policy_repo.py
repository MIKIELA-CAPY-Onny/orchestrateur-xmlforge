from __future__ import annotations

import logging
from typing import Any

from app.core.exceptions import ValidationError
from app.db.xmlforge_client import XmlForgeClient, get_client, sql_literal

logger = logging.getLogger("app.db.repositories.policy_repo")

LB_COLUMNS = "id, microservice_id, policy_type, description, is_active"
RETRY_COLUMNS = "id, microservice_id, max_attempts, delay_ms, backoff_factor, is_active"
ROUTE_COLUMNS = "id, microservice_id, rule_name, condition_expr, target_instance_id, priority, is_active"

_ALLOWED_LB_UPDATE = {"policy_type", "description", "is_active"}
_ALLOWED_RETRY_UPDATE = {"max_attempts", "delay_ms", "backoff_factor", "is_active"}
_ALLOWED_ROUTE_UPDATE = {"rule_name", "condition_expr", "target_instance_id", "priority", "is_active"}


def _set_clause(fields: dict[str, Any], allowed: set[str]) -> str:
    if not fields:
        raise ValidationError("Aucun champ a mettre a jour")
    parts: list[str] = []
    for key, value in fields.items():
        if key not in allowed:
            raise ValidationError(f"Champ non modifiable : {key}")
        parts.append(f"{key} = {sql_literal(value)}")
    return ", ".join(parts)


class PolicyRepository:
    def __init__(self, client: XmlForgeClient | None = None) -> None:
        self.client = client or get_client()

    def list_lb_policies_for_service(self, microservice_id: int) -> list[dict[str, Any]]:
        return self.client.fetch_all(
            f"SELECT {LB_COLUMNS} FROM load_balancing_policies WHERE microservice_id = {int(microservice_id)} "
            "ORDER BY id ASC LIMIT 20;"
        )

    def get_active_lb_policy(self, microservice_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {LB_COLUMNS} FROM load_balancing_policies WHERE microservice_id = {int(microservice_id)} "
            "AND is_active = TRUE LIMIT 1;"
        )

    def create_lb_policy(
        self,
        microservice_id: int,
        policy_type: str,
        description: str | None = None,
        is_active: bool = True,
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO load_balancing_policies (microservice_id, policy_type, description, is_active) VALUES "
            f"({int(microservice_id)}, {sql_literal(policy_type.strip().upper())}, "
            f"{sql_literal(description)}, {sql_literal(bool(is_active))});"
        )
        return self.client.insert_and_get_row(insert, None)

    def update_lb_policy(self, policy_id: int, fields: dict[str, Any]) -> int:
        return self.client.update(
            f"UPDATE load_balancing_policies SET {_set_clause(fields, _ALLOWED_LB_UPDATE)} "
            f"WHERE id = {int(policy_id)};"
        )

    def delete_lb_policy(self, policy_id: int) -> int:
        return self.client.delete(f"DELETE FROM load_balancing_policies WHERE id = {int(policy_id)};")

    def deactivate_other_lb_policies(self, microservice_id: int, except_id: int) -> int:
        return self.client.update(
            "UPDATE load_balancing_policies SET is_active = FALSE "
            f"WHERE microservice_id = {int(microservice_id)} AND id != {int(except_id)} AND is_active = TRUE;"
        )

    def list_retry_policies_for_service(self, microservice_id: int) -> list[dict[str, Any]]:
        return self.client.fetch_all(
            f"SELECT {RETRY_COLUMNS} FROM retry_policies WHERE microservice_id = {int(microservice_id)} "
            "ORDER BY id ASC LIMIT 20;"
        )

    def get_active_retry_policy(self, microservice_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {RETRY_COLUMNS} FROM retry_policies WHERE microservice_id = {int(microservice_id)} "
            "AND is_active = TRUE LIMIT 1;"
        )

    def create_retry_policy(
        self,
        microservice_id: int,
        max_attempts: int = 3,
        delay_ms: int = 1000,
        backoff_factor: float = 1.5,
        is_active: bool = True,
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO retry_policies (microservice_id, max_attempts, delay_ms, backoff_factor, is_active) VALUES "
            f"({int(microservice_id)}, {int(max_attempts)}, {int(delay_ms)}, "
            f"{sql_literal(float(backoff_factor))}, {sql_literal(bool(is_active))});"
        )
        return self.client.insert_and_get_row(insert, None)

    def update_retry_policy(self, policy_id: int, fields: dict[str, Any]) -> int:
        return self.client.update(
            f"UPDATE retry_policies SET {_set_clause(fields, _ALLOWED_RETRY_UPDATE)} WHERE id = {int(policy_id)};"
        )

    def delete_retry_policy(self, policy_id: int) -> int:
        return self.client.delete(f"DELETE FROM retry_policies WHERE id = {int(policy_id)};")

    def list_routing_rules(self, microservice_id: int, only_active: bool = False) -> list[dict[str, Any]]:
        """Alias historique de list_routing_rules_for_service (toutes regles par defaut)."""
        return self.list_routing_rules_for_service(microservice_id, only_active=only_active)

    def list_routing_rules_for_service(
        self, microservice_id: int, only_active: bool = True
    ) -> list[dict[str, Any]]:
        where = f"microservice_id = {int(microservice_id)}"
        if only_active:
            where += " AND is_active = TRUE"
        return self.client.fetch_all(
            f"SELECT {ROUTE_COLUMNS} FROM routing_rules WHERE {where} ORDER BY priority ASC LIMIT 100;"
        )

    def get_routing_rule_by_id(self, rule_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {ROUTE_COLUMNS} FROM routing_rules WHERE id = {int(rule_id)} LIMIT 1;"
        )

    def create_routing_rule(
        self,
        microservice_id: int,
        rule_name: str,
        condition_expr: str | None,
        target_instance_id: int | None,
        priority: int = 1,
        is_active: bool = True,
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO routing_rules (microservice_id, rule_name, condition_expr, target_instance_id, priority, is_active) VALUES "
            f"({int(microservice_id)}, {sql_literal(rule_name.strip())}, {sql_literal(condition_expr)}, "
            f"{sql_literal(target_instance_id)}, {int(priority)}, {sql_literal(bool(is_active))});"
        )
        return self.client.insert_and_get_row(insert, None)

    def update_routing_rule(self, rule_id: int, fields: dict[str, Any]) -> int:
        return self.client.update(
            f"UPDATE routing_rules SET {_set_clause(fields, _ALLOWED_ROUTE_UPDATE)} WHERE id = {int(rule_id)};"
        )

    def delete_routing_rule(self, rule_id: int) -> int:
        return self.client.delete(f"DELETE FROM routing_rules WHERE id = {int(rule_id)};")