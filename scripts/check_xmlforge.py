#!/usr/bin/env python3
"""Verification de la connectivite TCP/IP vers XMLForge sur le port 3307.

Controles effectues :
1. Connexion TCP
2. PING / PONG
3. AUTH avec identifiant TCP
4. Selection de la base avec USE
5. SELECT de controle sur la table roles
6. Fermeture propre de session

Usage :
    python scripts/check_xmlforge.py
    python scripts/check_xmlforge.py --verbose
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import struct
import sys
import time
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
MSG_PING = 5
MSG_PONG = 6
MSG_SELECT_DATABASE = 7
MSG_UNLOCK_TABLE = 8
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
    def __init__(self, message: str, error_code: str = "", code: int = 0):
        super().__init__(message)
        self.error_code = error_code
        self.code = code


def frame_message(message_type: int, payload: dict, encoding: str) -> bytes:
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode(encoding)
    header = bytes([message_type]) + struct.pack("!I", len(body))
    return header + body


def recv_exact(sock: socket.socket, size: int) -> bytes:
    data = b""
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise ConnectionError("Connexion fermee par le serveur pendant la lecture")
        data += chunk
    return data


def receive_message(sock: socket.socket, encoding: str) -> tuple[int, dict]:
    header = recv_exact(sock, 5)
    message_type = header[0]
    length = struct.unpack("!I", header[1:5])[0]
    if length > 32 * 1024 * 1024:
        raise XmlForgeError("Reponse serveur trop volumineuse")
    body = recv_exact(sock, length) if length > 0 else b"{}"
    payload = json.loads(body.decode(encoding))
    if not isinstance(payload, dict):
        raise XmlForgeError("Payload JSON invalide")
    return message_type, payload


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

    def _require_socket(self) -> socket.socket:
        if self.sock is None:
            raise ConnectionError("Socket TCP non connecte")
        return self.sock

    def _send(self, message_type: int, payload: dict) -> None:
        sock = self._require_socket()
        data = frame_message(message_type, payload, self.config.encoding)
        if len(data) - 5 > self.config.max_payload_bytes:
            raise XmlForgeError("Payload superieur a 8 Mio, envoi refuse")
        sock.sendall(data)

    def _receive(self) -> tuple[int, dict]:
        return receive_message(self._require_socket(), self.config.encoding)

    def ping(self) -> float:
        start = time.perf_counter()
        self._send(MSG_PING, {})
        message_type, _ = self._receive()
        if message_type != MSG_PONG:
            raise XmlForgeError(f"PONG attendu, recu type={message_type}")
        return (time.perf_counter() - start) * 1000.0

    def auth(self) -> str:
        if not self.config.username or not self.config.password:
            raise XmlForgeError("Identifiant TCP manquant dans .env")
        payload: dict = {
            "username": self.config.username,
            "password": self.config.password,
        }
        if self.config.database:
            payload["database"] = self.config.database
        self._send(MSG_AUTH, payload)
        message_type, data = self._receive()
        if message_type == MSG_ERROR:
            raise XmlForgeError(
                str(data.get("message", "Echec AUTH")),
                str(data.get("error_code", "")),
                int(data.get("code", 0)),
            )
        if message_type != MSG_RESPONSE or data.get("status") != 0:
            raise XmlForgeError(f"Reponse AUTH inattendue : {data}")
        token = str(data.get("session_token", ""))
        if not token:
            raise XmlForgeError("AUTH reussie mais session_token manquant")
        self.session_token = token
        return token

    def query(self, sql: str) -> dict:
        if not self.session_token:
            raise XmlForgeError("Session non authentifiee")
        self._send(MSG_QUERY, {"session_token": self.session_token, "query": sql})
        message_type, data = self._receive()
        if message_type == MSG_ERROR:
            raise XmlForgeError(
                str(data.get("message", "Erreur QUERY")),
                str(data.get("error_code", "")),
                int(data.get("code", 0)),
            )
        if message_type != MSG_RESPONSE or data.get("status") != 2:
            raise XmlForgeError(f"Reponse QUERY inattendue : {data}")
        result = data.get("result", {})
        return result if isinstance(result, dict) else {"value": result}

    def close_session(self) -> None:
        if not self.session_token or self.sock is None:
            return
        try:
            self._send(MSG_CLOSE, {"session_token": self.session_token})
            self._receive()
        except Exception:
            pass
        finally:
            self.session_token = None

    def close_socket(self) -> None:
        if self.sock is not None:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None


def run_checks(verbose: bool = False) -> int:
    config = XmlForgeConfig.from_env()
    print(f"Controle XMLForge {config.host}:{config.port} base={config.database}")
    conn = XmlForgeConnection(config)
    try:
        try:
            conn.connect()
        except Exception as exc:
            print(f"[FAIL] Connexion TCP : {exc}")
            return 1
        print("[OK] Connexion TCP etablie")

        try:
            latency = conn.ping()
            print(f"[OK] PING/PONG latence={latency:.1f} ms")
        except Exception as exc:
            print(f"[FAIL] PING : {exc}")
            return 1

        try:
            conn.auth()
            print("[OK] AUTH reussie, session_token obtenu")
        except XmlForgeError as exc:
            print(f"[FAIL] AUTH : {exc} error_code={exc.error_code}")
            return 1

        try:
            result = conn.query(f"USE {config.database};")
            if verbose:
                print(f"[INFO] USE result={result}")
            print(f"[OK] Base selectionnee : {config.database}")
        except XmlForgeError as exc:
            print(f"[FAIL] USE {config.database} : {exc} error_code={exc.error_code}")
            if exc.error_code == "DATABASE_NOT_FOUND":
                print("[INFO] Creez la base Orchestrateur dans XMLForge puis relancez init_db.py")
            return 1

        try:
            result = conn.query("SELECT * FROM roles LIMIT 5;")
            rows = result.get("rows", []) if isinstance(result, dict) else []
            print(f"[OK] SELECT roles : {len(rows)} ligne(s) lue(s)")
            if verbose:
                print(f"[INFO] roles={rows}")
        except XmlForgeError as exc:
            if exc.error_code in ("TABLE_NOT_FOUND", "COLUMN_NOT_FOUND"):
                print("[WARN] Connexion OK mais schema non initialise (roles introuvable)")
                print("[INFO] Executez : python scripts/init_db.py")
                return 0
            print(f"[FAIL] SELECT test : {exc} error_code={exc.error_code}")
            return 1

        print("Verification terminee : XMLForge accessible et operationnel")
        return 0
    finally:
        try:
            conn.close_session()
        finally:
            conn.close_socket()


def main() -> int:
    parser = argparse.ArgumentParser(description="Verifie la connexion TCP XMLForge")
    parser.add_argument("--verbose", action="store_true", help="Affiche les details JSON")
    args = parser.parse_args()
    return run_checks(verbose=args.verbose)


if __name__ == "__main__":
    sys.exit(main())