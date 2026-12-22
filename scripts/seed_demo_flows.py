#!/usr/bin/env python3
"""Injection des donnees de demonstration pour la soutenance.

Cree de maniere idempotente :
- un fournisseur demo et un consommateur demo
- trois microservices : svc-users, svc-catalog, svc-pay
- instances, endpoints, politiques LB et retry
- une cle API demo
- deux flux : sequentiel et parallele

Usage :
    python scripts/seed_demo_flows.py
    python scripts/seed_demo_flows.py --verbose
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    def load_dotenv(*args, **kwargs):  # type: ignore[no-redef]
        return False

try:
    import bcrypt

    HAS_BCRYPT = True
except ImportError:
    HAS_BCRYPT = False


MSG_AUTH = 1
MSG_QUERY = 2
MSG_RESPONSE = 3
MSG_ERROR = 4
MSG_CLOSE = 9

DEMO_PROVIDER_EMAIL = "provider.demo@orchestrateur.local"
DEMO_CONSUMER_EMAIL = "consumer.demo@orchestrateur.local"
DEMO_ADMIN_EMAIL = "admin@orchestrateur.local"
DEMO_API_KEY = "demo-shop-001-api-key-2026"


@dataclass
class XmlForgeConfig:
    host: str
    port: int
    username: str
    password: str
    database: str
    timeout: float
    encoding: str
    ms_users_url: str
    ms_catalog_url: str
    ms_pay_url: str

    @staticmethod
    def from_env() -> "XmlForgeConfig":
        project_root = Path(__file__).resolve().parent.parent
        load_dotenv(project_root / ".env", override=False)
        return XmlForgeConfig(
            host=os.getenv("XMLFORGE_TCP_HOST", "127.0.0.1"),
            port=int(os.getenv("XMLFORGE_TCP_PORT", "3307")),
            username=os.getenv("XMLFORGE_TCP_USERNAME", ""),
            password=os.getenv("XMLFORGE_TCP_PASSWORD", ""),
            database=os.getenv("XMLFORGE_TCP_DATABASE", "Orchestrateur"),
            timeout=float(os.getenv("XMLFORGE_TCP_TIMEOUT", "30.0")),
            encoding=os.getenv("XMLFORGE_TCP_ENCODING", "utf-8"),
            ms_users_url=os.getenv("MS_USERS_URL", "http://127.0.0.1:8081"),
            ms_catalog_url=os.getenv("MS_CATALOG_URL", "http://127.0.0.1:8082"),
            ms_pay_url=os.getenv("MS_PAY_URL", "http://127.0.0.1:8083"),
        )


class XmlForgeError(Exception):
    def __init__(self, message: str, error_code: str = ""):
        super().__init__(message)
        self.error_code = error_code


def frame_message(message_type: int, payload: dict, encoding: str) -> bytes:
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode(encoding)
    return bytes([message_type]) + struct.pack("!I", len(body)) + body


def recv_exact(sock: socket.socket, size: int) -> bytes:
    data = b""
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise ConnectionError("Connexion fermee pendant la lecture")
        data += chunk
    return data


def receive_message(sock: socket.socket, encoding: str) -> tuple[int, dict]:
    header = recv_exact(sock, 5)
    message_type = header[0]
    length = struct.unpack("!I", header[1:5])[0]
    body = recv_exact(sock, length) if length > 0 else b"{}"
    payload = json.loads(body.decode(encoding))
    return message_type, payload if isinstance(payload, dict) else {}


class XmlForgeConnection:
    def __init__(self, config: XmlForgeConfig):
        self.config = config
        self.sock: socket.socket | None = None
        self.session_token: str | None = None

    def connect(self) -> None:
        self.sock = socket.create_connection(
            (self.config.host, self.config.port), timeout=self.config.timeout
        )
        self.sock.settimeout(self.config.timeout)

    def auth(self) -> None:
        assert self.sock is not None
        payload = {"username": self.config.username, "password": self.config.password}
        if self.config.database:
            payload["database"] = self.config.database
        self.sock.sendall(frame_message(MSG_AUTH, payload, self.config.encoding))
        message_type, data = receive_message(self.sock, self.config.encoding)
        if message_type == MSG_ERROR:
            raise XmlForgeError(str(data.get("message")), str(data.get("error_code", "")))
        token = str(data.get("session_token", ""))
        if message_type != MSG_RESPONSE or not token:
            raise XmlForgeError("AUTH echouee")
        self.session_token = token

    def query(self, sql: str) -> dict:
        assert self.sock is not None
        if not self.session_token:
            raise XmlForgeError("Session non authentifiee")
        self.sock.sendall(
            frame_message(
                MSG_QUERY,
                {"session_token": self.session_token, "query": sql},
                self.config.encoding,
            )
        )
        message_type, data = receive_message(self.sock, self.config.encoding)
        if message_type == MSG_ERROR:
            raise XmlForgeError(str(data.get("message")), str(data.get("error_code", "")))
        result = data.get("result", {})
        return result if isinstance(result, dict) else {}

    def close(self) -> None:
        try:
            if self.sock is not None and self.session_token:
                self.sock.sendall(
                    frame_message(
                        MSG_CLOSE, {"session_token": self.session_token}, self.config.encoding
                    )
                )
        except Exception:
            pass
        finally:
            if self.sock is not None:
                try:
                    self.sock.close()
                except Exception:
                    pass
                self.sock = None
            self.session_token = None


def sql_str(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def sql_val(value: object) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    return sql_str(str(value))


def extract_rows(result: dict) -> list[dict]:
    rows = result.get("rows", [])
    return rows if isinstance(rows, list) else []


def select_one(conn: XmlForgeConnection, sql: str) -> dict | None:
    rows = extract_rows(conn.query(sql))
    return rows[0] if rows else None


def hash_with_bcrypt(plain: str) -> str:
    if not HAS_BCRYPT:
        raise RuntimeError("bcrypt est requis : pip install bcrypt==4.2.1")
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def get_role_id(conn: XmlForgeConnection, name: str) -> int | None:
    row = select_one(conn, f"SELECT id FROM roles WHERE name = {sql_str(name)} LIMIT 1;")
    return int(row["id"]) if row else None


def get_user_id(conn: XmlForgeConnection, email: str) -> int | None:
    row = select_one(conn, f"SELECT id FROM users WHERE email = {sql_str(email)} LIMIT 1;")
    return int(row["id"]) if row else None


def ensure_user(
    conn: XmlForgeConnection, email: str, full_name: str, password: str, role_id: int
) -> int:
    existing = get_user_id(conn, email)
    if existing is not None:
        print(f"[SKIP] users {email} existe id={existing}")
        return existing
    hashed = hash_with_bcrypt(password)
    result = conn.query(
        "INSERT INTO users (email, full_name, password_hash, role_id, is_active) VALUES "
        f"({sql_str(email)}, {sql_str(full_name)}, {sql_str(hashed)}, {role_id}, TRUE);"
    )
    row = result.get("row", {})
    new_id = int(row.get("id")) if isinstance(row, dict) and row.get("id") is not None else None
    if new_id is None:
        new_id = get_user_id(conn, email)
    assert new_id is not None
    print(f"[OK] users {email} cree id={new_id}")
    return new_id


def ensure_provider(conn: XmlForgeConnection, user_id: int) -> int:
    row = select_one(conn, f"SELECT id FROM providers WHERE user_id = {user_id} LIMIT 1;")
    if row:
        print(f"[SKIP] providers user_id={user_id} id={row['id']}")
        return int(row["id"])
    result = conn.query(
        "INSERT INTO providers (user_id, company_name, contact_email, phone, description) VALUES "
        f"({user_id}, 'Demo Provider SARL', {sql_str(DEMO_PROVIDER_EMAIL)}, '+24100000001', "
        "'Fournisseur de demonstration Users Catalog Pay');"
    )
    row_data = result.get("row", {})
    new_id = int(row_data["id"]) if isinstance(row_data, dict) and "id" in row_data else None
    if new_id is None:
        found = select_one(conn, f"SELECT id FROM providers WHERE user_id = {user_id} LIMIT 1;")
        assert found is not None
        new_id = int(found["id"])
    print(f"[OK] providers cree id={new_id}")
    return new_id


def ensure_consumer(conn: XmlForgeConnection, user_id: int) -> int:
    row = select_one(conn, f"SELECT id FROM consumers WHERE user_id = {user_id} LIMIT 1;")
    if row:
        print(f"[SKIP] consumers user_id={user_id} id={row['id']}")
        return int(row["id"])
    result = conn.query(
        "INSERT INTO consumers (user_id, application_name, description) VALUES "
        f"({user_id}, 'Demo Shop App', 'Application consommatrice de demonstration');"
    )
    row_data = result.get("row", {})
    new_id = int(row_data["id"]) if isinstance(row_data, dict) and "id" in row_data else None
    if new_id is None:
        found = select_one(conn, f"SELECT id FROM consumers WHERE user_id = {user_id} LIMIT 1;")
        assert found is not None
        new_id = int(found["id"])
    print(f"[OK] consumers cree id={new_id}")
    return new_id


def get_category_id(conn: XmlForgeConnection, name: str) -> int | None:
    row = select_one(
        conn, f"SELECT id FROM service_categories WHERE name = {sql_str(name)} LIMIT 1;"
    )
    return int(row["id"]) if row else None


def ensure_microservice(
    conn: XmlForgeConnection,
    provider_id: int,
    category_id: int | None,
    name: str,
    protocol: str,
    base_url: str,
    description: str,
) -> int:
    row = select_one(conn, f"SELECT id FROM microservices WHERE name = {sql_str(name)} LIMIT 1;")
    if row:
        print(f"[SKIP] microservices {name} id={row['id']}")
        return int(row["id"])
    result = conn.query(
        "INSERT INTO microservices (provider_id, category_id, name, version, description, "
        "protocol, base_url, status) VALUES "
        f"({provider_id}, {sql_val(category_id)}, {sql_str(name)}, '1.0.0', "
        f"{sql_str(description)}, {sql_str(protocol)}, {sql_str(base_url)}, 'ACTIVE');"
    )
    row_data = result.get("row", {})
    if isinstance(row_data, dict) and "id" in row_data:
        new_id = int(row_data["id"])
    else:
        found = select_one(
            conn, f"SELECT id FROM microservices WHERE name = {sql_str(name)} LIMIT 1;"
        )
        assert found is not None
        new_id = int(found["id"])
    print(f"[OK] microservices {name} cree id={new_id}")
    return new_id


def ensure_instance(
    conn: XmlForgeConnection, microservice_id: int, instance_name: str, host: str, port: int
) -> int:
    row = select_one(
        conn,
        "SELECT id FROM service_instances WHERE microservice_id = "
        f"{microservice_id} AND instance_name = {sql_str(instance_name)} LIMIT 1;",
    )
    if row:
        print(f"[SKIP] instance {instance_name} id={row['id']}")
        return int(row["id"])
    result = conn.query(
        "INSERT INTO service_instances (microservice_id, instance_name, host, port, protocol, "
        "status, weight, is_active) VALUES "
        f"({microservice_id}, {sql_str(instance_name)}, {sql_str(host)}, {port}, "
        "'HTTP', 'UP', 1, TRUE);"
    )
    row_data = result.get("row", {})
    if isinstance(row_data, dict) and "id" in row_data:
        return int(row_data["id"])
    found = select_one(
        conn,
        f"SELECT id FROM service_instances WHERE microservice_id = {microservice_id} "
        f"AND instance_name = {sql_str(instance_name)} LIMIT 1;",
    )
    assert found is not None
    print(f"[OK] instance {instance_name} cree id={found['id']}")
    return int(found["id"])


def ensure_endpoint(
    conn: XmlForgeConnection, microservice_id: int, path: str, method: str, description: str
) -> None:
    row = select_one(
        conn,
        f"SELECT id FROM service_endpoints WHERE microservice_id = {microservice_id} "
        f"AND path = {sql_str(path)} AND http_method = {sql_str(method)} LIMIT 1;",
    )
    if row:
        return
    conn.query(
        "INSERT INTO service_endpoints (microservice_id, path, http_method, description) VALUES "
        f"({microservice_id}, {sql_str(path)}, {sql_str(method)}, {sql_str(description)});"
    )
    print(f"[OK] endpoint {method} {path} pour service {microservice_id}")


def ensure_lb_policy(conn: XmlForgeConnection, microservice_id: int) -> None:
    row = select_one(
        conn,
        f"SELECT id FROM load_balancing_policies WHERE microservice_id = {microservice_id} LIMIT 1;",
    )
    if row:
        return
    conn.query(
        "INSERT INTO load_balancing_policies (microservice_id, policy_type, description, is_active) "
        f"VALUES ({microservice_id}, 'ROUND_ROBIN', 'Distribution sequentielle demo', TRUE);"
    )
    print(f"[OK] LB ROUND_ROBIN pour service {microservice_id}")


def ensure_retry_policy(conn: XmlForgeConnection, microservice_id: int) -> None:
    row = select_one(
        conn,
        f"SELECT id FROM retry_policies WHERE microservice_id = {microservice_id} LIMIT 1;",
    )
    if row:
        return
    conn.query(
        "INSERT INTO retry_policies (microservice_id, max_attempts, delay_ms, backoff_factor, is_active) "
        f"VALUES ({microservice_id}, 3, 1000, 1.5, TRUE);"
    )
    print(f"[OK] retry 3x1000ms pour service {microservice_id}")


def ensure_api_credential(conn: XmlForgeConnection, consumer_id: int) -> None:
    row = select_one(
        conn,
        f"SELECT id FROM api_credentials WHERE api_key = {sql_str(DEMO_API_KEY)} LIMIT 1;",
    )
    if row:
        print(f"[SKIP] api_credentials {DEMO_API_KEY} existe")
        return
    secret_hash = hash_with_bcrypt("demo-secret-001-change-me")
    conn.query(
        "INSERT INTO api_credentials (consumer_id, api_key, secret_hash, is_active) VALUES "
        f"({consumer_id}, {sql_str(DEMO_API_KEY)}, {sql_str(secret_hash)}, TRUE);"
    )
    print(f"[OK] api_credentials {DEMO_API_KEY} cree")


def ensure_flow(
    conn: XmlForgeConnection, name: str, description: str, protocol: str, created_by: int | None
) -> int:
    row = select_one(conn, f"SELECT id FROM orchestration_flows WHERE name = {sql_str(name)} LIMIT 1;")
    if row:
        print(f"[SKIP] flow {name} id={row['id']}")
        return int(row["id"])
    result = conn.query(
        "INSERT INTO orchestration_flows (name, description, protocol, created_by, is_active) VALUES "
        f"({sql_str(name)}, {sql_str(description)}, {sql_str(protocol)}, {sql_val(created_by)}, TRUE);"
    )
    row_data = result.get("row", {})
    if isinstance(row_data, dict) and "id" in row_data:
        new_id = int(row_data["id"])
    else:
        found = select_one(
            conn, f"SELECT id FROM orchestration_flows WHERE name = {sql_str(name)} LIMIT 1;"
        )
        assert found is not None
        new_id = int(found["id"])
    print(f"[OK] flow {name} cree id={new_id}")
    return new_id


def flow_has_steps(conn: XmlForgeConnection, flow_id: int) -> bool:
    row = select_one(conn, f"SELECT id FROM flow_steps WHERE flow_id = {flow_id} LIMIT 1;")
    return row is not None


def create_step(
    conn: XmlForgeConnection,
    flow_id: int,
    step_order: int,
    microservice_id: int,
    operation_name: str,
    execution_mode: str,
    depends_on: int | None,
    timeout_ms: int = 15000,
) -> int:
    result = conn.query(
        "INSERT INTO flow_steps (flow_id, step_order, microservice_id, operation_name, "
        "execution_mode, depends_on_step_id, timeout_ms, is_active) VALUES "
        f"({flow_id}, {step_order}, {microservice_id}, {sql_str(operation_name)}, "
        f"{sql_str(execution_mode)}, {sql_val(depends_on)}, {timeout_ms}, TRUE);"
    )
    row_data = result.get("row", {})
    if isinstance(row_data, dict) and "id" in row_data:
        return int(row_data["id"])
    found = select_one(
        conn,
        f"SELECT id FROM flow_steps WHERE flow_id = {flow_id} AND step_order = {step_order} LIMIT 1;",
    )
    assert found is not None
    return int(found["id"])


def seed_all(conn: XmlForgeConnection, config: XmlForgeConfig) -> None:
    provider_role = get_role_id(conn, "PROVIDER")
    consumer_role = get_role_id(conn, "CONSUMER")
    if provider_role is None or consumer_role is None:
        raise RuntimeError("Roles PROVIDER/CONSUMER absents, executez init_db.py d abord")

    provider_user = ensure_user(
        conn, DEMO_PROVIDER_EMAIL, "Fournisseur Demo", "Provider123!", provider_role
    )
    consumer_user = ensure_user(
        conn, DEMO_CONSUMER_EMAIL, "Consommateur Demo", "Consumer123!", consumer_role
    )
    provider_id = ensure_provider(conn, provider_user)
    consumer_id = ensure_consumer(conn, consumer_user)

    admin_id = get_user_id(conn, DEMO_ADMIN_EMAIL)
    created_by = admin_id if admin_id is not None else provider_user

    cat_auth = get_category_id(conn, "Authentification")
    cat_catalog = get_category_id(conn, "Catalogue")
    cat_pay = get_category_id(conn, "Paiement")

    users_svc = ensure_microservice(
        conn, provider_id, cat_auth, "svc-users", "REST", config.ms_users_url,
        "Service utilisateurs mock : verification et profil",
    )
    catalog_svc = ensure_microservice(
        conn, provider_id, cat_catalog, "svc-catalog", "REST", config.ms_catalog_url,
        "Service catalogue mock : consultation et reservation",
    )
    pay_svc = ensure_microservice(
        conn, provider_id, cat_pay, "svc-pay", "SOAP", config.ms_pay_url,
        "Service paiement mock : traitement SOAP",
    )

    ensure_instance(conn, users_svc, "users-01", "127.0.0.1", 8081)
    ensure_instance(conn, catalog_svc, "catalog-01", "127.0.0.1", 8082)
    ensure_instance(conn, pay_svc, "pay-01", "127.0.0.1", 8083)

    ensure_endpoint(conn, users_svc, "/health", "GET", "Sonde de sante")
    ensure_endpoint(conn, users_svc, "/api/users/verify", "POST", "Verification utilisateur")
    ensure_endpoint(conn, catalog_svc, "/health", "GET", "Sonde de sante")
    ensure_endpoint(conn, catalog_svc, "/api/catalog/items", "GET", "Liste catalogue")
    ensure_endpoint(conn, catalog_svc, "/api/catalog/reserve", "POST", "Reservation article")
    ensure_endpoint(conn, pay_svc, "/soap", "POST", "Endpoint SOAP paiement")

    for svc in (users_svc, catalog_svc, pay_svc):
        ensure_lb_policy(conn, svc)
        ensure_retry_policy(conn, svc)

    ensure_api_credential(conn, consumer_id)

    seq_flow = ensure_flow(
        conn, "Demo Commande Sequentielle",
        "Verification utilisateur puis reservation puis paiement, en sequence",
        "REST", created_by,
    )
    if not flow_has_steps(conn, seq_flow):
        s1 = create_step(conn, seq_flow, 1, users_svc, "verifyUser", "SEQUENTIAL", None)
        s2 = create_step(conn, seq_flow, 2, catalog_svc, "reserveItem", "SEQUENTIAL", s1)
        create_step(conn, seq_flow, 3, pay_svc, "processPayment", "SEQUENTIAL", s2)
        print(f"[OK] 3 etapes sequentielles pour flow {seq_flow}")
    else:
        print(f"[SKIP] etapes du flow {seq_flow} existantes")

    par_flow = ensure_flow(
        conn, "Demo Commande Parallele",
        "Catalogue et paiement en parallele puis verification",
        "REST", created_by,
    )
    if not flow_has_steps(conn, par_flow):
        p1 = create_step(conn, par_flow, 1, catalog_svc, "getItem", "PARALLEL", None)
        create_step(conn, par_flow, 2, pay_svc, "processPayment", "PARALLEL", None)
        create_step(conn, par_flow, 3, users_svc, "verifyUser", "SEQUENTIAL", p1)
        print(f"[OK] 3 etapes paralleles pour flow {par_flow}")
    else:
        print(f"[SKIP] etapes du flow {par_flow} existantes")


def main() -> int:
    parser = argparse.ArgumentParser(description="Injecte les donnees demo")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--no-transaction", action="store_true", help="Desactive BEGIN/COMMIT")
    args = parser.parse_args()

    config = XmlForgeConfig.from_env()
    conn = XmlForgeConnection(config)
    try:
        conn.connect()
        print(f"[OK] TCP {config.host}:{config.port}")
        conn.auth()
        print("[OK] AUTH")
        conn.query(f"USE {config.database};")
        print(f"[OK] USE {config.database}")

        use_tx = not args.no_transaction
        if use_tx:
            conn.query("BEGIN;")
        try:
            seed_all(conn, config)
            if use_tx:
                conn.query("COMMIT;")
                print("[OK] COMMIT demo")
        except Exception:
            if use_tx:
                try:
                    conn.query("ROLLBACK;")
                    print("[INFO] ROLLBACK demo")
                except Exception:
                    pass
            raise
        print("Seed demo termine avec succes")
        if args.verbose:
            print(f"[INFO] API key demo : {DEMO_API_KEY}")
        return 0
    except XmlForgeError as exc:
        print(f"[FAIL] XMLForge : {exc} error_code={exc.error_code}")
        return 1
    except Exception as exc:
        print(f"[FAIL] {exc}")
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())