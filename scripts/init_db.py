#!/usr/bin/env python3
"""Initialisation controlee du schema XMLForge pour la base Orchestrateur.

Applique dans l ordre :
1. sql/01_schema_xmlforge.sql : tables, contraintes, index
2. sql/02_seed_initial.sql : roles, categories, admin initial

Les commentaires SQL sont supprimes cote client car XMLForge ne les accepte pas.
Chaque instruction est envoyee separement par TCP sur le port 3307.

Usage :
    python scripts/init_db.py
    python scripts/init_db.py --skip-seed
    python scripts/init_db.py --continue-on-error --verbose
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


MSG_AUTH = 1
MSG_QUERY = 2
MSG_RESPONSE = 3
MSG_ERROR = 4
MSG_CLOSE = 9


@dataclass
class XmlForgeConfig:
    host: str
    port: int
    username: str
    password: str
    database: str
    timeout: float
    encoding: str
    max_payload_bytes: int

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
            max_payload_bytes=int(os.getenv("XMLFORGE_TCP_MAX_PAYLOAD_BYTES", "8388608")),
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

    def _send(self, message_type: int, payload: dict) -> None:
        assert self.sock is not None
        data = frame_message(message_type, payload, self.config.encoding)
        if len(data) - 5 > self.config.max_payload_bytes:
            raise XmlForgeError("Payload superieur a 8 Mio")
        self.sock.sendall(data)

    def _receive(self) -> tuple[int, dict]:
        assert self.sock is not None
        return receive_message(self.sock, self.config.encoding)

    def auth(self) -> None:
        payload: dict = {"username": self.config.username, "password": self.config.password}
        if self.config.database:
            payload["database"] = self.config.database
        self._send(MSG_AUTH, payload)
        message_type, data = self._receive()
        if message_type == MSG_ERROR:
            raise XmlForgeError(str(data.get("message")), str(data.get("error_code", "")))
        if message_type != MSG_RESPONSE or data.get("status") != 0:
            raise XmlForgeError(f"AUTH inattendue : {data}")
        token = str(data.get("session_token", ""))
        if not token:
            raise XmlForgeError("session_token manquant")
        self.session_token = token

    def query(self, sql: str) -> dict:
        if not self.session_token:
            raise XmlForgeError("Session non authentifiee")
        self._send(MSG_QUERY, {"session_token": self.session_token, "query": sql})
        message_type, data = self._receive()
        if message_type == MSG_ERROR:
            raise XmlForgeError(str(data.get("message")), str(data.get("error_code", "")))
        if message_type != MSG_RESPONSE or data.get("status") != 2:
            raise XmlForgeError(f"QUERY inattendue : {data}")
        result = data.get("result", {})
        return result if isinstance(result, dict) else {}

    def close(self) -> None:
        try:
            if self.session_token and self.sock is not None:
                self._send(MSG_CLOSE, {"session_token": self.session_token})
                try:
                    self._receive()
                except Exception:
                    pass
        except Exception:
            pass
        finally:
            self.session_token = None
            if self.sock is not None:
                try:
                    self.sock.close()
                except Exception:
                    pass
                self.sock = None


def strip_sql_comments(sql: str) -> str:
    res: list[str] = []
    i = 0
    n = len(sql)
    in_str = False
    while i < n:
        if in_str:
            if sql[i] == "'":
                if i + 1 < n and sql[i + 1] == "'":
                    res.append("''")
                    i += 2
                    continue
                in_str = False
                res.append("'")
                i += 1
                continue
            res.append(sql[i])
            i += 1
            continue
        if sql[i] == "'":
            in_str = True
            res.append("'")
            i += 1
            continue
        if sql[i] == "-" and i + 1 < n and sql[i + 1] == "-":
            while i < n and sql[i] != "\n":
                i += 1
            if i < n:
                res.append("\n")
                i += 1
            continue
        if sql[i] == "/" and i + 1 < n and sql[i + 1] == "*":
            i += 2
            while i < n and not (sql[i] == "*" and i + 1 < n and sql[i + 1] == "/"):
                i += 1
            i += 2 if i < n else 0
            res.append(" ")
            continue
        res.append(sql[i])
        i += 1
    return "".join(res)


def split_sql_statements(sql: str) -> list[str]:
    statements: list[str] = []
    buf: list[str] = []
    in_str = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if in_str:
            if ch == "'":
                if i + 1 < n and sql[i + 1] == "'":
                    buf.append("''")
                    i += 2
                    continue
                in_str = False
                buf.append("'")
                i += 1
                continue
            buf.append(ch)
            i += 1
            continue
        if ch == "'":
            in_str = True
            buf.append(ch)
            i += 1
            continue
        if ch == ";":
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def load_sql_statements(path: Path) -> list[str]:
    if not path.exists():
        raise FileNotFoundError(f"Fichier SQL introuvable : {path}")
    text = path.read_text(encoding="utf-8")
    cleaned = strip_sql_comments(text)
    return split_sql_statements(cleaned)


def ensure_database(conn: XmlForgeConnection, database: str) -> None:
    try:
        conn.query(f"USE {database};")
        print(f"[OK] USE {database}")
        return
    except XmlForgeError as exc:
        if exc.error_code != "DATABASE_NOT_FOUND":
            raise
        print(f"[INFO] Base {database} absente, creation en cours")
    conn.query(f"CREATE DATABASE {database};")
    print(f"[OK] CREATE DATABASE {database}")
    conn.query(f"USE {database};")
    print(f"[OK] USE {database}")


def execute_statements(
    conn: XmlForgeConnection,
    statements: list[str],
    label: str,
    continue_on_error: bool = False,
    verbose: bool = False,
) -> tuple[int, int]:
    ok = 0
    failed = 0
    total = len(statements)
    for idx, stmt in enumerate(statements, start=1):
        preview = " ".join(stmt.split())[:90]
        try:
            result = conn.query(stmt + ";")
            ok += 1
            if verbose:
                print(f"[OK] {label} {idx}/{total} : {preview} -> {result}")
            else:
                print(f"[OK] {label} {idx}/{total} : {preview}")
        except XmlForgeError as exc:
            failed += 1
            print(f"[FAIL] {label} {idx}/{total} : {preview}")
            print(f"       Erreur : {exc} error_code={exc.error_code}")
            if not continue_on_error:
                raise
    return ok, failed


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialise le schema XMLForge")
    parser.add_argument("--schema", default="sql/01_schema_xmlforge.sql")
    parser.add_argument("--seed", default="sql/02_seed_initial.sql")
    parser.add_argument("--skip-seed", action="store_true")
    parser.add_argument("--continue-on-error", action="store_true")
    parser.add_argument("--use-transaction-for-seed", action="store_true", default=True)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent.parent
    schema_path = (project_root / args.schema).resolve() if not Path(args.schema).is_absolute() else Path(args.schema)
    seed_path = (project_root / args.seed).resolve() if not Path(args.seed).is_absolute() else Path(args.seed)

    config = XmlForgeConfig.from_env()
    conn = XmlForgeConnection(config)
    try:
        conn.connect()
        print(f"[OK] TCP {config.host}:{config.port}")
        conn.auth()
        print("[OK] AUTH")
        ensure_database(conn, config.database)

        schema_stmts = load_sql_statements(schema_path)
        print(f"[INFO] Schema : {len(schema_stmts)} instructions dans {schema_path.name}")
        execute_statements(conn, schema_stmts, "SCHEMA", args.continue_on_error, args.verbose)

        if not args.skip_seed:
            seed_stmts = load_sql_statements(seed_path)
            print(f"[INFO] Seed : {len(seed_stmts)} instructions dans {seed_path.name}")
            if args.use_transaction_for_seed:
                try:
                    conn.query("BEGIN;")
                    execute_statements(conn, seed_stmts, "SEED", False, args.verbose)
                    conn.query("COMMIT;")
                    print("[OK] Seed valide avec COMMIT")
                except Exception:
                    try:
                        conn.query("ROLLBACK;")
                        print("[INFO] Seed annule avec ROLLBACK")
                    except Exception:
                        pass
                    raise
            else:
                execute_statements(conn, seed_stmts, "SEED", args.continue_on_error, args.verbose)

        verify = conn.query("SELECT * FROM roles LIMIT 10;")
        rows = verify.get("rows", [])
        print(f"[OK] Verification roles : {len(rows)} ligne(s)")
        print("Initialisation terminee avec succes")
        return 0
    except FileNotFoundError as exc:
        print(f"[FAIL] {exc}")
        return 1
    except XmlForgeError as exc:
        print(f"[FAIL] XMLForge : {exc} error_code={exc.error_code}")
        return 1
    except ConnectionError as exc:
        print(f"[FAIL] TCP : {exc}")
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())