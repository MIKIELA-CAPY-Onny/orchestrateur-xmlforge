from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from app.core.exceptions import ValidationError
from app.core.security import to_db_timestamp
from app.db.xmlforge_client import XmlForgeClient, get_client, sql_literal

logger = logging.getLogger("app.db.repositories.registry_repo")

CAT_COLUMNS = "id, name, description"
PROVIDER_COLUMNS = "id, user_id, company_name, contact_email, phone, description, created_at"
CONSUMER_COLUMNS = "id, user_id, application_name, description, created_at"
SERVICE_COLUMNS = (
    "id, provider_id, category_id, name, version, description, protocol, base_url, status, "
    "created_at, updated_at"
)
INSTANCE_COLUMNS = (
    "id, microservice_id, instance_name, host, port, protocol, status, weight, is_active, "
    "last_heartbeat"
)
ENDPOINT_COLUMNS = "id, microservice_id, path, http_method, description"
WSDL_COLUMNS = "id, microservice_id, source_url, content, version, uploaded_at"
WSDL_OP_COLUMNS = "id, wsdl_id, operation_name, input_message, output_message, description"
CONFIG_COLUMNS = "id, microservice_id, config_key, config_value, description"

_ALLOWED_SERVICE_UPDATE = {
    "provider_id", "category_id", "name", "version", "description",
    "protocol", "base_url", "status",
}
_ALLOWED_INSTANCE_UPDATE = {
    "instance_name", "host", "port", "protocol", "status", "weight",
    "is_active", "last_heartbeat",
}
_ALLOWED_ENDPOINT_UPDATE = {"path", "http_method", "description"}
_ALLOWED_WSDL_UPDATE = {"source_url", "content", "version"}
_ALLOWED_CONFIG_UPDATE = {"config_value", "description"}
_ALLOWED_PROVIDER_UPDATE = {"company_name", "contact_email", "phone", "description"}
_ALLOWED_CONSUMER_UPDATE = {"application_name", "description"}
_ALLOWED_CATEGORY_UPDATE = {"name", "description"}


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


class RegistryRepository:
    def __init__(self, client: XmlForgeClient | None = None) -> None:
        self.client = client or get_client()

    def list_categories(self) -> list[dict[str, Any]]:
        return self.client.fetch_all(f"SELECT {CAT_COLUMNS} FROM service_categories ORDER BY name ASC LIMIT 100;")

    def get_category_by_id(self, category_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {CAT_COLUMNS} FROM service_categories WHERE id = {int(category_id)} LIMIT 1;"
        )

    def get_category_by_name(self, name: str) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {CAT_COLUMNS} FROM service_categories WHERE name = {sql_literal(name.strip())} LIMIT 1;"
        )

    def create_category(self, name: str, description: str | None = None) -> dict[str, Any]:
        insert = (
            "INSERT INTO service_categories (name, description) VALUES "
            f"({sql_literal(name.strip())}, {sql_literal(description)});"
        )
        fallback = (
            f"SELECT {CAT_COLUMNS} FROM service_categories WHERE name = {sql_literal(name.strip())} LIMIT 1;"
        )
        return self.client.insert_and_get_row(insert, fallback)

    def update_category(self, category_id: int, fields: dict[str, Any]) -> int:
        return self.client.update(
            f"UPDATE service_categories SET {_set_clause(fields, _ALLOWED_CATEGORY_UPDATE)} "
            f"WHERE id = {int(category_id)};"
        )

    def delete_category(self, category_id: int) -> int:
        return self.client.delete(f"DELETE FROM service_categories WHERE id = {int(category_id)};")

    def get_provider_by_id(self, provider_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {PROVIDER_COLUMNS} FROM providers WHERE id = {int(provider_id)} LIMIT 1;"
        )

    def get_provider_by_user_id(self, user_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {PROVIDER_COLUMNS} FROM providers WHERE user_id = {int(user_id)} LIMIT 1;"
        )

    def list_providers(self, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        limit, offset = _limit_offset(limit, offset)
        return self.client.fetch_all(
            f"SELECT {PROVIDER_COLUMNS} FROM providers ORDER BY id ASC LIMIT {limit} OFFSET {offset};"
        )

    def create_provider(
        self,
        user_id: int,
        company_name: str,
        contact_email: str | None = None,
        phone: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO providers (user_id, company_name, contact_email, phone, description) VALUES "
            f"({int(user_id)}, {sql_literal(company_name.strip())}, {sql_literal(contact_email)}, "
            f"{sql_literal(phone)}, {sql_literal(description)});"
        )
        fallback = f"SELECT {PROVIDER_COLUMNS} FROM providers WHERE user_id = {int(user_id)} LIMIT 1;"
        return self.client.insert_and_get_row(insert, fallback)

    def update_provider(self, provider_id: int, fields: dict[str, Any]) -> int:
        return self.client.update(
            f"UPDATE providers SET {_set_clause(fields, _ALLOWED_PROVIDER_UPDATE)} WHERE id = {int(provider_id)};"
        )

    def delete_provider(self, provider_id: int) -> int:
        return self.client.delete(f"DELETE FROM providers WHERE id = {int(provider_id)};")

    def get_consumer_by_id(self, consumer_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {CONSUMER_COLUMNS} FROM consumers WHERE id = {int(consumer_id)} LIMIT 1;"
        )

    def get_consumer_by_user_id(self, user_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {CONSUMER_COLUMNS} FROM consumers WHERE user_id = {int(user_id)} LIMIT 1;"
        )

    def list_consumers(self, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        limit, offset = _limit_offset(limit, offset)
        return self.client.fetch_all(
            f"SELECT {CONSUMER_COLUMNS} FROM consumers ORDER BY id ASC LIMIT {limit} OFFSET {offset};"
        )

    def create_consumer(self, user_id: int, application_name: str, description: str | None = None) -> dict[str, Any]:
        insert = (
            "INSERT INTO consumers (user_id, application_name, description) VALUES "
            f"({int(user_id)}, {sql_literal(application_name.strip())}, {sql_literal(description)});"
        )
        fallback = f"SELECT {CONSUMER_COLUMNS} FROM consumers WHERE user_id = {int(user_id)} LIMIT 1;"
        return self.client.insert_and_get_row(insert, fallback)

    def update_consumer(self, consumer_id: int, fields: dict[str, Any]) -> int:
        return self.client.update(
            f"UPDATE consumers SET {_set_clause(fields, _ALLOWED_CONSUMER_UPDATE)} WHERE id = {int(consumer_id)};"
        )

    def delete_consumer(self, consumer_id: int) -> int:
        return self.client.delete(f"DELETE FROM consumers WHERE id = {int(consumer_id)};")

    def get_microservice_by_id(self, service_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {SERVICE_COLUMNS} FROM microservices WHERE id = {int(service_id)} LIMIT 1;"
        )

    def get_microservice_by_name(self, name: str) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {SERVICE_COLUMNS} FROM microservices WHERE name = {sql_literal(name.strip())} LIMIT 1;"
        )

    def list_microservices(
        self,
        limit: int = 100,
        offset: int = 0,
        provider_id: int | None = None,
        category_id: int | None = None,
        status: str | None = None,
        protocol: str | None = None,
        search: str | None = None,
    ) -> list[dict[str, Any]]:
        limit, offset = _limit_offset(limit, offset)
        filters: list[str] = []
        if provider_id is not None:
            filters.append(f"provider_id = {int(provider_id)}")
        if category_id is not None:
            filters.append(f"category_id = {int(category_id)}")
        if status:
            filters.append(f"status = {sql_literal(status.strip().upper())}")
        if protocol:
            filters.append(f"protocol = {sql_literal(protocol.strip().upper())}")
        if search and search.strip():
            pattern = sql_literal(f"%{search.strip()}%")
            filters.append(f"(name LIKE {pattern} OR description LIKE {pattern})")
        where = f" WHERE {' AND '.join(filters)}" if filters else ""
        return self.client.fetch_all(
            f"SELECT {SERVICE_COLUMNS} FROM microservices{where} ORDER BY id ASC LIMIT {limit} OFFSET {offset};"
        )

    def list_microservices_with_details(
        self, limit: int = 100, offset: int = 0, provider_id: int | None = None
    ) -> list[dict[str, Any]]:
        limit, offset = _limit_offset(limit, offset)
        where = f" WHERE m.provider_id = {int(provider_id)}" if provider_id is not None else ""
        return self.client.fetch_all(
            "SELECT m.id, m.name, m.version, m.protocol, m.status, m.base_url, "
            "p.company_name AS provider_name, c.name AS category_name "
            "FROM microservices m LEFT JOIN providers p ON m.provider_id = p.id "
            f"LEFT JOIN service_categories c ON m.category_id = c.id{where} "
            f"ORDER BY m.id ASC LIMIT {limit} OFFSET {offset};"
        )

    def create_microservice(
        self,
        provider_id: int,
        category_id: int | None,
        name: str,
        version: str = "1.0.0",
        description: str | None = None,
        protocol: str = "REST",
        base_url: str | None = None,
        status: str = "ACTIVE",
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO microservices (provider_id, category_id, name, version, description, protocol, base_url, status) VALUES "
            f"({int(provider_id)}, {sql_literal(category_id)}, {sql_literal(name.strip())}, "
            f"{sql_literal(version)}, {sql_literal(description)}, {sql_literal(protocol.strip().upper())}, "
            f"{sql_literal(base_url)}, {sql_literal(status.strip().upper())});"
        )
        fallback = (
            "SELECT id FROM microservices WHERE provider_id = "
            f"{int(provider_id)} AND name = {sql_literal(name.strip())} ORDER BY id DESC LIMIT 1;"
        )
        row = self.client.insert_and_get_row(insert, None)
        if row.get("id") is not None:
            return row
        found = self.client.fetch_one(
            f"SELECT {SERVICE_COLUMNS} FROM microservices WHERE provider_id = {int(provider_id)} "
            f"AND name = {sql_literal(name.strip())} ORDER BY id DESC LIMIT 1;"
        )
        return found or row

    def update_microservice(self, service_id: int, fields: dict[str, Any]) -> int:
        return self.client.update(
            f"UPDATE microservices SET {_set_clause(fields, _ALLOWED_SERVICE_UPDATE)} WHERE id = {int(service_id)};"
        )

    def delete_microservice(self, service_id: int) -> int:
        return self.client.delete(f"DELETE FROM microservices WHERE id = {int(service_id)};")

    def get_instance_by_id(self, instance_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {INSTANCE_COLUMNS} FROM service_instances WHERE id = {int(instance_id)} LIMIT 1;"
        )

    def list_instances_for_service(
        self, microservice_id: int, only_active: bool | None = None
    ) -> list[dict[str, Any]]:
        where = f"microservice_id = {int(microservice_id)}"
        if only_active is True:
            where += " AND is_active = TRUE AND status = 'UP'"
        elif only_active is False:
            where += " AND is_active = FALSE"
        return self.client.fetch_all(
            f"SELECT {INSTANCE_COLUMNS} FROM service_instances WHERE {where} ORDER BY id ASC LIMIT 100;"
        )

    def list_all_instances(
        self, limit: int = 100, offset: int = 0, status: str | None = None
    ) -> list[dict[str, Any]]:
        limit, offset = _limit_offset(limit, offset)
        where = f" WHERE status = {sql_literal(status.strip().upper())}" if status else ""
        return self.client.fetch_all(
            f"SELECT {INSTANCE_COLUMNS} FROM service_instances{where} ORDER BY id ASC LIMIT {limit} OFFSET {offset};"
        )

    def create_instance(
        self,
        microservice_id: int,
        instance_name: str,
        host: str,
        port: int,
        protocol: str = "HTTP",
        status: str = "UP",
        weight: int = 1,
        is_active: bool = True,
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO service_instances (microservice_id, instance_name, host, port, protocol, status, weight, is_active) VALUES "
            f"({int(microservice_id)}, {sql_literal(instance_name.strip())}, {sql_literal(host.strip())}, "
            f"{int(port)}, {sql_literal(protocol.strip().upper())}, {sql_literal(status.strip().upper())}, "
            f"{int(weight)}, {sql_literal(bool(is_active))});"
        )
        fallback = (
            f"SELECT {INSTANCE_COLUMNS} FROM service_instances WHERE microservice_id = {int(microservice_id)} "
            f"AND instance_name = {sql_literal(instance_name.strip())} LIMIT 1;"
        )
        return self.client.insert_and_get_row(insert, fallback)

    def update_instance(self, instance_id: int, fields: dict[str, Any]) -> int:
        return self.client.update(
            f"UPDATE service_instances SET {_set_clause(fields, _ALLOWED_INSTANCE_UPDATE)} "
            f"WHERE id = {int(instance_id)};"
        )

    def delete_instance(self, instance_id: int) -> int:
        return self.client.delete(f"DELETE FROM service_instances WHERE id = {int(instance_id)};")

    def update_heartbeat(self, instance_id: int, status: str, when: datetime | str) -> int:
        ts = sql_literal(to_db_timestamp(when) if isinstance(when, datetime) else str(when).strip())
        return self.client.update(
            f"UPDATE service_instances SET status = {sql_literal(status.strip().upper())}, "
            f"last_heartbeat = {ts} WHERE id = {int(instance_id)};"
        )

    def get_endpoint_by_id(self, endpoint_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {ENDPOINT_COLUMNS} FROM service_endpoints WHERE id = {int(endpoint_id)} LIMIT 1;"
        )

    def list_endpoints_for_service(self, microservice_id: int) -> list[dict[str, Any]]:
        return self.client.fetch_all(
            f"SELECT {ENDPOINT_COLUMNS} FROM service_endpoints WHERE microservice_id = {int(microservice_id)} "
            "ORDER BY id ASC LIMIT 100;"
        )

    def create_endpoint(
        self, microservice_id: int, path: str, http_method: str = "GET", description: str | None = None
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO service_endpoints (microservice_id, path, http_method, description) VALUES "
            f"({int(microservice_id)}, {sql_literal(path.strip())}, {sql_literal(http_method.strip().upper())}, "
            f"{sql_literal(description)});"
        )
        fallback = (
            f"SELECT {ENDPOINT_COLUMNS} FROM service_endpoints WHERE microservice_id = {int(microservice_id)} "
            f"AND path = {sql_literal(path.strip())} AND http_method = {sql_literal(http_method.strip().upper())} LIMIT 1;"
        )
        return self.client.insert_and_get_row(insert, fallback)

    def update_endpoint(self, endpoint_id: int, fields: dict[str, Any]) -> int:
        return self.client.update(
            f"UPDATE service_endpoints SET {_set_clause(fields, _ALLOWED_ENDPOINT_UPDATE)} "
            f"WHERE id = {int(endpoint_id)};"
        )

    def delete_endpoint(self, endpoint_id: int) -> int:
        return self.client.delete(f"DELETE FROM service_endpoints WHERE id = {int(endpoint_id)};")

    def get_wsdl_by_id(self, wsdl_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {WSDL_COLUMNS} FROM wsdl_descriptions WHERE id = {int(wsdl_id)} LIMIT 1;"
        )

    def list_wsdl_for_service(self, microservice_id: int) -> list[dict[str, Any]]:
        return self.client.fetch_all(
            f"SELECT {WSDL_COLUMNS} FROM wsdl_descriptions WHERE microservice_id = {int(microservice_id)} "
            "ORDER BY id DESC LIMIT 20;"
        )

    def get_wsdl_for_service(self, microservice_id: int) -> dict[str, Any] | None:
        rows = self.list_wsdl_for_service(microservice_id)
        return rows[0] if rows else None

    def create_wsdl(
        self,
        microservice_id: int,
        source_url: str | None,
        content: str,
        version: str = "1.0",
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO wsdl_descriptions (microservice_id, source_url, content, version) VALUES "
            f"({int(microservice_id)}, {sql_literal(source_url)}, {sql_literal(content)}, {sql_literal(version)});"
        )
        return self.client.insert_and_get_row(insert, None)

    def update_wsdl(self, wsdl_id: int, fields: dict[str, Any]) -> int:
        return self.client.update(
            f"UPDATE wsdl_descriptions SET {_set_clause(fields, _ALLOWED_WSDL_UPDATE)} WHERE id = {int(wsdl_id)};"
        )

    def delete_wsdl(self, wsdl_id: int) -> int:
        return self.client.delete(f"DELETE FROM wsdl_descriptions WHERE id = {int(wsdl_id)};")

    def list_operations_for_wsdl(self, wsdl_id: int) -> list[dict[str, Any]]:
        return self.client.fetch_all(
            f"SELECT {WSDL_OP_COLUMNS} FROM wsdl_operations WHERE wsdl_id = {int(wsdl_id)} ORDER BY id ASC LIMIT 200;"
        )

    def create_operation(
        self,
        wsdl_id: int,
        operation_name: str,
        input_message: str | None = None,
        output_message: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO wsdl_operations (wsdl_id, operation_name, input_message, output_message, description) VALUES "
            f"({int(wsdl_id)}, {sql_literal(operation_name.strip())}, {sql_literal(input_message)}, "
            f"{sql_literal(output_message)}, {sql_literal(description)});"
        )
        return self.client.insert_and_get_row(insert, None)

    def delete_operations_for_wsdl(self, wsdl_id: int) -> int:
        return self.client.delete(f"DELETE FROM wsdl_operations WHERE wsdl_id = {int(wsdl_id)};")

    def list_configurations_for_service(self, microservice_id: int) -> list[dict[str, Any]]:
        return self.client.fetch_all(
            f"SELECT {CONFIG_COLUMNS} FROM service_configurations WHERE microservice_id = {int(microservice_id)} "
            "ORDER BY id ASC LIMIT 100;"
        )

    def get_configuration(self, microservice_id: int, config_key: str) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {CONFIG_COLUMNS} FROM service_configurations WHERE microservice_id = {int(microservice_id)} "
            f"AND config_key = {sql_literal(config_key.strip())} LIMIT 1;"
        )

    def create_configuration(
        self,
        microservice_id: int,
        config_key: str,
        config_value: str | None,
        description: str | None = None,
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO service_configurations (microservice_id, config_key, config_value, description) VALUES "
            f"({int(microservice_id)}, {sql_literal(config_key.strip())}, {sql_literal(config_value)}, "
            f"{sql_literal(description)});"
        )
        fallback = (
            f"SELECT {CONFIG_COLUMNS} FROM service_configurations WHERE microservice_id = {int(microservice_id)} "
            f"AND config_key = {sql_literal(config_key.strip())} LIMIT 1;"
        )
        return self.client.insert_and_get_row(insert, fallback)

    def update_configuration(self, config_id: int, fields: dict[str, Any]) -> int:
        return self.client.update(
            f"UPDATE service_configurations SET {_set_clause(fields, _ALLOWED_CONFIG_UPDATE)} "
            f"WHERE id = {int(config_id)};"
        )

    def delete_configuration(self, config_id: int) -> int:
        return self.client.delete(f"DELETE FROM service_configurations WHERE id = {int(config_id)};")

    def upsert_configuration(
        self,
        microservice_id: int,
        config_key: str,
        config_value: str | None,
        description: str | None = None,
    ) -> dict[str, Any]:
        existing = self.get_configuration(microservice_id, config_key)
        if existing and existing.get("id") is not None:
            self.update_configuration(int(existing["id"]), {"config_value": config_value, "description": description})
            refreshed = self.get_configuration(microservice_id, config_key)
            return refreshed or existing
        return self.create_configuration(microservice_id, config_key, config_value, description)