from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from app.core.exceptions import ValidationError
from app.core.security import to_db_timestamp
from app.db.xmlforge_client import XmlForgeClient, get_client, sql_literal

logger = logging.getLogger("app.db.repositories.auth_repo")

USER_COLUMNS = "id, email, full_name, password_hash, role_id, is_active, created_at, last_login"
ROLE_COLUMNS = "id, name, description"
SESSION_COLUMNS = "id, user_id, token, issued_at, expires_at, is_active"
CRED_COLUMNS = "id, consumer_id, api_key, secret_hash, is_active, created_at, expires_at"
_ALLOWED_USER_UPDATE = {"full_name", "password_hash", "role_id", "is_active", "last_login"}


def _limit_offset(limit: int = 100, offset: int = 0) -> tuple[int, int]:
    if limit < 1 or limit > 1000:
        raise ValidationError("limit doit etre entre 1 et 1000")
    if offset < 0:
        raise ValidationError("offset doit etre positif")
    return int(limit), int(offset)


def _ts(value: datetime | str | None) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, datetime):
        return sql_literal(to_db_timestamp(value))
    text = str(value).strip()
    if not text or text.upper() == "NULL":
        return "NULL"
    return sql_literal(text)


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


class AuthRepository:
    def __init__(self, client: XmlForgeClient | None = None) -> None:
        self.client = client or get_client()

    def list_roles(self) -> list[dict[str, Any]]:
        return self.client.fetch_all(f"SELECT {ROLE_COLUMNS} FROM roles ORDER BY id ASC LIMIT 100;")

    def get_role_by_id(self, role_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {ROLE_COLUMNS} FROM roles WHERE id = {int(role_id)} LIMIT 1;"
        )

    def get_role_by_name(self, name: str) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {ROLE_COLUMNS} FROM roles WHERE name = {sql_literal(name.strip().upper())} LIMIT 1;"
        )

    def get_user_by_id(self, user_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {USER_COLUMNS} FROM users WHERE id = {int(user_id)} LIMIT 1;"
        )

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {USER_COLUMNS} FROM users WHERE email = {sql_literal(email.strip())} LIMIT 1;"
        )

    def get_user_by_username_or_email(self, identifier: str) -> dict[str, Any] | None:
        """Recherche un utilisateur par email, ou par nom complet si l'identifiant n'est pas un email."""
        value = (identifier or "").strip()
        if not value:
            return None
        if "@" in value:
            user = self.get_user_by_email(value)
            if user:
                return user
        return self.client.fetch_one(
            f"SELECT {USER_COLUMNS} FROM users WHERE full_name = {sql_literal(value)} LIMIT 1;"
        )

    def get_user_with_role(self, user_id: int) -> dict[str, Any] | None:
        return self.client.fetch_one(
            "SELECT u.id, u.email, u.full_name, u.password_hash, u.role_id, u.is_active, "
            "u.created_at, u.last_login, r.name AS role_name "
            "FROM users u INNER JOIN roles r ON u.role_id = r.id "
            f"WHERE u.id = {int(user_id)} LIMIT 1;"
        )

    def get_user_with_role_by_email(self, email: str) -> dict[str, Any] | None:
        return self.client.fetch_one(
            "SELECT u.id, u.email, u.full_name, u.password_hash, u.role_id, u.is_active, "
            "u.created_at, u.last_login, r.name AS role_name "
            "FROM users u INNER JOIN roles r ON u.role_id = r.id "
            f"WHERE u.email = {sql_literal(email.strip())} LIMIT 1;"
        )

    def list_users(
        self,
        limit: int = 100,
        offset: int = 0,
        role_id: int | None = None,
        is_active: bool | None = None,
        search: str | None = None,
    ) -> list[dict[str, Any]]:
        limit, offset = _limit_offset(limit, offset)
        filters: list[str] = []
        if role_id is not None:
            filters.append(f"role_id = {int(role_id)}")
        if is_active is not None:
            filters.append(f"is_active = {sql_literal(bool(is_active))}")
        if search and search.strip():
            pattern = sql_literal(f"%{search.strip()}%")
            filters.append(f"(email LIKE {pattern} OR full_name LIKE {pattern})")
        where = f" WHERE {' AND '.join(filters)}" if filters else ""
        return self.client.fetch_all(
            f"SELECT {USER_COLUMNS} FROM users{where} ORDER BY id ASC LIMIT {limit} OFFSET {offset};"
        )

    def count_users(self, role_id: int | None = None, is_active: bool | None = None) -> int:
        filters: list[str] = []
        if role_id is not None:
            filters.append(f"role_id = {int(role_id)}")
        if is_active is not None:
            filters.append(f"is_active = {sql_literal(bool(is_active))}")
        where = " AND ".join(filters) if filters else None
        return self.client.count("users", where)

    def create_user(
        self, email: str, full_name: str, password_hash: str, role_id: int, is_active: bool = True
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO users (email, full_name, password_hash, role_id, is_active) VALUES "
            f"({sql_literal(email.strip())}, {sql_literal(full_name.strip())}, "
            f"{sql_literal(password_hash)}, {int(role_id)}, {sql_literal(bool(is_active))});"
        )
        fallback = f"SELECT {USER_COLUMNS} FROM users WHERE email = {sql_literal(email.strip())} LIMIT 1;"
        return self.client.insert_and_get_row(insert, fallback)

    def update_user(self, user_id: int, fields: dict[str, Any]) -> int:
        clause = _set_clause(fields, _ALLOWED_USER_UPDATE)
        return self.client.update(f"UPDATE users SET {clause} WHERE id = {int(user_id)};")

    def update_last_login(self, user_id: int, when: datetime | str) -> int:
        return self.client.update(
            f"UPDATE users SET last_login = {_ts(when)} WHERE id = {int(user_id)};"
        )

    def deactivate_user(self, user_id: int) -> int:
        return self.client.update(f"UPDATE users SET is_active = FALSE WHERE id = {int(user_id)};")

    def user_exists(self, email: str) -> bool:
        row = self.client.fetch_one(
            f"SELECT id FROM users WHERE email = {sql_literal(email.strip())} LIMIT 1;"
        )
        return row is not None

    def create_session(
        self, user_id: int, token: str, expires_at: datetime | str | None
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO session_tokens (user_id, token, expires_at, is_active) VALUES "
            f"({int(user_id)}, {sql_literal(token)}, {_ts(expires_at)}, TRUE);"
        )
        fallback = f"SELECT {SESSION_COLUMNS} FROM session_tokens WHERE token = {sql_literal(token)} LIMIT 1;"
        return self.client.insert_and_get_row(insert, fallback)

    def get_session_by_token(self, token: str) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {SESSION_COLUMNS} FROM session_tokens WHERE token = {sql_literal(token)} LIMIT 1;"
        )

    def list_active_sessions_for_user(self, user_id: int, limit: int = 20) -> list[dict[str, Any]]:
        limit, _ = _limit_offset(limit, 0)
        return self.client.fetch_all(
            f"SELECT {SESSION_COLUMNS} FROM session_tokens WHERE user_id = {int(user_id)} "
            f"AND is_active = TRUE ORDER BY id DESC LIMIT {limit};"
        )

    def deactivate_session(self, token: str) -> int:
        return self.client.update(
            f"UPDATE session_tokens SET is_active = FALSE WHERE token = {sql_literal(token)};"
        )

    def deactivate_user_sessions(self, user_id: int) -> int:
        return self.client.update(
            f"UPDATE session_tokens SET is_active = FALSE WHERE user_id = {int(user_id)} AND is_active = TRUE;"
        )

    def create_api_credential(
        self,
        consumer_id: int,
        api_key: str,
        secret_hash: str,
        expires_at: datetime | str | None = None,
    ) -> dict[str, Any]:
        insert = (
            "INSERT INTO api_credentials (consumer_id, api_key, secret_hash, is_active, expires_at) VALUES "
            f"({int(consumer_id)}, {sql_literal(api_key)}, {sql_literal(secret_hash)}, TRUE, {_ts(expires_at)});"
        )
        fallback = (
            f"SELECT {CRED_COLUMNS} FROM api_credentials WHERE api_key = {sql_literal(api_key)} LIMIT 1;"
        )
        return self.client.insert_and_get_row(insert, fallback)

    def get_api_credential_by_key(self, api_key: str) -> dict[str, Any] | None:
        return self.client.fetch_one(
            f"SELECT {CRED_COLUMNS} FROM api_credentials WHERE api_key = {sql_literal(api_key)} LIMIT 1;"
        )

    def list_credentials_for_consumer(
        self, consumer_id: int, only_active: bool = True
    ) -> list[dict[str, Any]]:
        where = f"consumer_id = {int(consumer_id)}"
        if only_active:
            where += " AND is_active = TRUE"
        return self.client.fetch_all(
            f"SELECT {CRED_COLUMNS} FROM api_credentials WHERE {where} ORDER BY id ASC LIMIT 100;"
        )

    def deactivate_credential(self, credential_id: int) -> int:
        return self.client.update(
            f"UPDATE api_credentials SET is_active = FALSE WHERE id = {int(credential_id)};"
        )

    def deactivate_credential_by_key(self, api_key: str) -> int:
        return self.client.update(
            f"UPDATE api_credentials SET is_active = FALSE WHERE api_key = {sql_literal(api_key)};"
        )

    def get_consumer_id_for_user(self, user_id: int) -> int | None:
        row = self.client.fetch_one(
            f"SELECT id FROM consumers WHERE user_id = {int(user_id)} LIMIT 1;"
        )
        return int(row["id"]) if row and row.get("id") is not None else None

    def get_provider_id_for_user(self, user_id: int) -> int | None:
        row = self.client.fetch_one(
            f"SELECT id FROM providers WHERE user_id = {int(user_id)} LIMIT 1;"
        )
        return int(row["id"]) if row and row.get("id") is not None else None