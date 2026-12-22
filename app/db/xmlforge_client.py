from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import queue
import re
import socket
import struct
import threading
import time
from collections.abc import Iterator
from datetime import datetime
from typing import Any

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AppException,
    ValidationError,
    XmlForgeConnectionError,
    XmlForgeQueryError,
    xmlforge_exception_from_error_code,
)
from app.core.security import sanitize_sensitive, to_db_timestamp

MSG_AUTH = 1
MSG_QUERY = 2
MSG_RESPONSE = 3
MSG_ERROR = 4
MSG_PING = 5
MSG_PONG = 6
MSG_SELECT_DATABASE = 7
MSG_UNLOCK_TABLE = 8
MSG_CLOSE = 9

MAX_RESPONSE_BYTES = 32 * 1024 * 1024
RETRYABLE_ERROR_CODES = {"AUTH_FAILED", "DATABASE_NOT_SELECTED"}
_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_WHERE_RE = re.compile(r"\bwhere\b", re.IGNORECASE)

logger = logging.getLogger("app.db.xmlforge_client")


def _escape_sql_string(value: str) -> str:
    return value.replace("'", "''")


def sql_literal(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(float(value))
    if isinstance(value, datetime):
        return "'" + to_db_timestamp(value) + "'"
    return "'" + _escape_sql_string(str(value)) + "'"


def ensure_where_clause(sql: str, operation: str) -> None:
    if not _WHERE_RE.search(sql):
        raise ValidationError(f"{operation} exige une clause WHERE")


def _rows_from_result(result: dict[str, Any]) -> list[dict[str, Any]]:
    rows = result.get("rows", [])
    if isinstance(rows, list):
        return [r for r in rows if isinstance(r, dict)]
    if "count" in result:
        return [{"count": result.get("count"), "table": result.get("table")}]
    return []


def _count_from_result(result: dict[str, Any]) -> int:
    if "count" in result:
        try:
            return int(result.get("count") or 0)
        except (TypeError, ValueError):
            return 0
    rows = result.get("rows", [])
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        first = rows[0]
        for key in ("count", "total", "COUNT(*)", "count(*)"):
            if key in first:
                try:
                    return int(first[key] or 0)
                except (TypeError, ValueError):
                    return 0
        try:
            return int(next(iter(first.values())) or 0)
        except (TypeError, ValueError, StopIteration):
            return 0
    return 0


def _validate_identifier(name: str) -> str:
    if not _IDENTIFIER_RE.match(name):
        raise ValidationError(f"Identifiant SQL invalide : {name}")
    return name


def _clean_secret(value: str | None) -> str:
    cleaned = (value or "").strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in ("'", '"'):
        cleaned = cleaned[1:-1].strip()
    return cleaned


class TcpConnection:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.sock: socket.socket | None = None
        self.session_token: str | None = None
        self.database_selected: str | None = None
        self.last_activity: float = 0.0
        self._lock = threading.RLock()
        self._log = logging.getLogger("app.db.xmlforge_client.connection")

    @property
    def is_connected(self) -> bool:
        return self.sock is not None and self.session_token is not None

    def connect(self) -> None:
        with self._lock:
            if self.sock is not None:
                return
            try:
                sock = socket.create_connection(
                    (self.settings.XMLFORGE_TCP_HOST, self.settings.XMLFORGE_TCP_PORT),
                    timeout=self.settings.XMLFORGE_TCP_TIMEOUT,
                )
                sock.settimeout(self.settings.XMLFORGE_TCP_TIMEOUT)
            except (socket.timeout, ConnectionError, OSError) as exc:
                raise XmlForgeConnectionError(f"Connexion TCP impossible : {exc}") from exc
            self.sock = sock

    def ensure_connected(self) -> None:
        with self._lock:
            if self.sock is None:
                self.connect()

    def is_idle_expired(self) -> bool:
        if self.last_activity == 0.0:
            return False
        limit = self.settings.XMLFORGE_TCP_IDLE_TIMEOUT_MINUTES * 60
        return (time.monotonic() - self.last_activity) > limit

    def _frame(self, message_type: int, payload: dict[str, Any]) -> bytes:
        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode(
            self.settings.XMLFORGE_TCP_ENCODING
        )
        if len(body) > self.settings.XMLFORGE_TCP_MAX_PAYLOAD_BYTES:
            raise ValidationError("Payload superieur a 8 Mio, envoi refuse")
        return bytes([message_type]) + struct.pack("!I", len(body)) + body

    def _send_raw(self, message_type: int, payload: dict[str, Any]) -> None:
        if self.sock is None:
            raise XmlForgeConnectionError("Socket TCP non connecte")
        data = self._frame(message_type, payload)
        try:
            self.sock.sendall(data)
        except (socket.timeout, ConnectionError, OSError) as exc:
            self._drop_connection()
            raise XmlForgeConnectionError(f"Envoi TCP echoue : {exc}") from exc

    def _recv_exact_raw(self, size: int) -> bytes:
        if self.sock is None:
            raise XmlForgeConnectionError("Socket TCP non connecte")
        data = b""
        while len(data) < size:
            try:
                chunk = self.sock.recv(size - len(data))
            except socket.timeout as exc:
                raise XmlForgeConnectionError("Delai TCP depasse") from exc
            except (ConnectionError, OSError) as exc:
                self._drop_connection()
                raise XmlForgeConnectionError(f"Lecture TCP impossible : {exc}") from exc
            if not chunk:
                self._drop_connection()
                raise XmlForgeConnectionError("Connexion fermee par le serveur")
            data += chunk
        return data

    def _receive_raw(self) -> tuple[int, dict[str, Any]]:
        header = self._recv_exact_raw(5)
        message_type = header[0]
        length = struct.unpack("!I", header[1:5])[0]
        if length > MAX_RESPONSE_BYTES:
            raise XmlForgeQueryError("Reponse serveur trop volumineuse")
        body = self._recv_exact_raw(length) if length > 0 else b"{}"
        try:
            payload = json.loads(body.decode(self.settings.XMLFORGE_TCP_ENCODING))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise XmlForgeConnectionError("Reponse JSON invalide") from exc
        if not isinstance(payload, dict):
            raise XmlForgeConnectionError("Payload JSON invalide")
        return message_type, payload

    def _drop_connection(self) -> None:
        try:
            if self.sock is not None:
                self.sock.close()
        except Exception:
            pass
        self.sock = None
        self.session_token = None
        self.database_selected = None

    def _raise_for_error(self, payload: dict[str, Any], query_preview: str = "") -> None:
        message = str(payload.get("message", "Erreur XMLForge"))
        error_code = payload.get("error_code")
        code = str(error_code) if error_code else None
        details: dict[str, Any] = {}
        if query_preview:
            details["query_preview"] = query_preview[:200]
        raise xmlforge_exception_from_error_code(code, message, details or None)

    def ping(self) -> float:
        with self._lock:
            self.ensure_connected()
            start = time.perf_counter()
            self._send_raw(MSG_PING, {})
            message_type, payload = self._receive_raw()
            if message_type == MSG_ERROR:
                self._raise_for_error(payload)
            if message_type != MSG_PONG:
                raise XmlForgeConnectionError(f"PONG attendu, recu type={message_type}")
            latency = (time.perf_counter() - start) * 1000.0
            self.last_activity = time.monotonic()
            return latency

    def auth(self) -> str:
        with self._lock:
            self.ensure_connected()
            username = _clean_secret(self.settings.XMLFORGE_TCP_USERNAME)
            password = _clean_secret(self.settings.XMLFORGE_TCP_PASSWORD)
            if not username or not password:
                raise XmlForgeConnectionError("Identifiant TCP manquant dans la configuration")
            payload: dict[str, Any] = {
                "username": username,
                "password": password,
            }
            database = _clean_secret(self.settings.XMLFORGE_TCP_DATABASE)
            if database:
                payload["database"] = database
            self._send_raw(MSG_AUTH, payload)
            message_type, data = self._receive_raw()
            if message_type == MSG_ERROR:
                self.session_token = None
                self._raise_for_error(data)
            if message_type != MSG_RESPONSE or data.get("status") != 0:
                self.session_token = None
                raise XmlForgeConnectionError(f"Reponse AUTH inattendue : {data}")
            token = str(data.get("session_token", ""))
            if not token:
                raise XmlForgeConnectionError("AUTH reussie mais session_token manquant")
            self.session_token = token
            self.database_selected = None
            self.last_activity = time.monotonic()
            return token

    def use_database(self, database: str | None = None) -> dict[str, Any]:
        with self._lock:
            target = _clean_secret(database or self.settings.XMLFORGE_TCP_DATABASE)
            _validate_identifier(target)
            if not self.session_token:
                self.auth()
            result = self._query_once(f"USE {target};")
            self.database_selected = target
            return result

    def select_database_message(self, database: str | None = None) -> dict[str, Any]:
        with self._lock:
            target = _clean_secret(database or self.settings.XMLFORGE_TCP_DATABASE)
            _validate_identifier(target)
            if not self.session_token:
                self.auth()
            assert self.session_token is not None
            self._send_raw(MSG_SELECT_DATABASE, {"session_token": self.session_token, "database": target})
            message_type, data = self._receive_raw()
            if message_type == MSG_ERROR:
                self._raise_for_error(data)
            if message_type != MSG_RESPONSE:
                raise XmlForgeQueryError(f"SELECT_DATABASE inattendu : {data}")
            self.database_selected = target
            self.last_activity = time.monotonic()
            result = data.get("result", {})
            return result if isinstance(result, dict) else {}

    def unlock_table(self, table: str, key: str) -> dict[str, Any]:
        with self._lock:
            _validate_identifier(table)
            if not self.session_token:
                self.auth()
            assert self.session_token is not None
            self._send_raw(MSG_UNLOCK_TABLE, {"session_token": self.session_token, "table": table, "key": key})
            message_type, data = self._receive_raw()
            if message_type == MSG_ERROR:
                self._raise_for_error(data)
            self.last_activity = time.monotonic()
            result = data.get("result", {})
            return result if isinstance(result, dict) else {}

    def _query_once(
        self,
        sql: str,
        expected_version: int | None = None,
        table_key: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if self.sock is None or not self.session_token:
                raise XmlForgeConnectionError("Session non authentifiee")
            payload: dict[str, Any] = {"session_token": self.session_token, "query": sql}
            if expected_version is not None:
                payload["expected_version"] = expected_version
            if table_key is not None:
                payload["table_key"] = table_key
            self._send_raw(MSG_QUERY, payload)
            message_type, data = self._receive_raw()
            if message_type == MSG_ERROR:
                self._raise_for_error(data, sql)
            if message_type != MSG_RESPONSE or data.get("status") != 2:
                raise XmlForgeQueryError(f"Reponse QUERY inattendue : {data}")
            self.last_activity = time.monotonic()
            result = data.get("result", {})
            return result if isinstance(result, dict) else {}

    def _reconnect_and_auth(self) -> None:
        with self._lock:
            self._drop_connection()
            self.connect()
            self.auth()
            if self.settings.XMLFORGE_TCP_AUTO_USE_DATABASE:
                self.use_database()

    def query(
        self,
        sql: str,
        expected_version: int | None = None,
        table_key: str | None = None,
    ) -> dict[str, Any]:
        text = (sql or "").strip()
        if not text:
            raise ValidationError("Requete SQL vide")
        with self._lock:
            self.ensure_connected()
            if self.is_idle_expired():
                self._reconnect_and_auth()
            if not self.session_token:
                self.auth()
            if self.settings.XMLFORGE_TCP_AUTO_USE_DATABASE and self.database_selected is None:
                self.use_database()
            try:
                return self._query_once(text, expected_version, table_key)
            except XmlForgeConnectionError:
                self._reconnect_and_auth()
                return self._query_once(text, expected_version, table_key)
            except AppException as exc:
                code = getattr(exc, "error_code", None)
                if code in RETRYABLE_ERROR_CODES:
                    self.database_selected = None
                    self._reconnect_and_auth()
                    return self._query_once(text, expected_version, table_key)
                raise

    def close(self) -> None:
        with self._lock:
            try:
                if self.sock is not None and self.session_token:
                    try:
                        self._send_raw(MSG_CLOSE, {"session_token": self.session_token})
                        try:
                            self._receive_raw()
                        except Exception:
                            pass
                    except Exception:
                        pass
            finally:
                self._drop_connection()


class XmlForgeConnectionPool:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        min_size = getattr(
            self.settings,
            "XMLFORGE_TCP_POOL_MIN_SIZE",
            getattr(self.settings, "xmlforge_pool_min", getattr(self.settings, "XMLFORGE_POOL_MIN", 1)),
        )
        max_size = getattr(
            self.settings,
            "XMLFORGE_TCP_POOL_MAX_SIZE",
            getattr(self.settings, "xmlforge_pool_max", getattr(self.settings, "XMLFORGE_POOL_MAX", 10)),
        )
        self.min_size = max(0, int(min_size))
        self.max_size = max(self.min_size or 1, int(max_size))
        self._queue: queue.Queue = queue.Queue(maxsize=self.max_size)
        self._created = 0
        self._lock = threading.Lock()
        self._closed = False

    def _create_connection(self) -> TcpConnection:
        conn = TcpConnection(self.settings)
        conn.connect()
        conn.auth()
        if self.settings.XMLFORGE_TCP_AUTO_USE_DATABASE:
            conn.use_database()
        return conn

    def _is_usable(self, conn: TcpConnection) -> bool:
        return conn.sock is not None

    def _discard(self, conn: TcpConnection) -> None:
        try:
            conn.close()
        except Exception:
            pass
        with self._lock:
            if self._created > 0:
                self._created -= 1

    def acquire(self, timeout: float | None = None) -> TcpConnection:
        if self._closed:
            raise XmlForgeConnectionError("Pool TCP ferme")
        try:
            conn = self._queue.get_nowait()
            if self._is_usable(conn):
                return conn
            self._discard(conn)
        except queue.Empty:
            pass
        with self._lock:
            can_create = self._created < self.max_size
            if can_create:
                self._created += 1
        if can_create:
            try:
                return self._create_connection()
            except Exception:
                with self._lock:
                    if self._created > 0:
                        self._created -= 1
                raise
        wait_timeout = timeout if timeout is not None else self.settings.XMLFORGE_TCP_TIMEOUT
        try:
            conn = self._queue.get(block=True, timeout=wait_timeout)
        except queue.Empty as exc:
            raise XmlForgeConnectionError("Pool TCP epuise, delai d attente depasse") from exc
        if self._is_usable(conn):
            return conn
        self._discard(conn)
        with self._lock:
            can_create = self._created < self.max_size
            if can_create:
                self._created += 1
        if can_create:
            try:
                return self._create_connection()
            except Exception:
                with self._lock:
                    if self._created > 0:
                        self._created -= 1
                raise
        raise XmlForgeConnectionError("Connexion TCP inutilisable")

    def release(self, conn: TcpConnection) -> None:
        if self._closed:
            self._discard(conn)
            return
        if not self._is_usable(conn):
            with self._lock:
                if self._created > 0:
                    self._created -= 1
            return
        try:
            self._queue.put_nowait(conn)
        except queue.Full:
            self._discard(conn)

    def close_all(self) -> None:
        self._closed = True
        while True:
            try:
                conn = self._queue.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except Exception:
                pass
        with self._lock:
            self._created = 0

    def stats(self) -> dict[str, Any]:
        return {
            "created": self._created,
            "available": self._queue.qsize(),
            "max_size": self.max_size,
            "closed": self._closed,
        }


class XmlForgeTransaction:
    def __init__(self, conn: TcpConnection) -> None:
        self._conn = conn
        self._active = True

    def _ensure_active(self) -> None:
        if not self._active:
            raise XmlForgeQueryError("Transaction non active")

    def query(self, sql: str) -> dict[str, Any]:
        self._ensure_active()
        return self._conn.query(sql)

    def fetch_all(self, sql: str) -> list[dict[str, Any]]:
        return _rows_from_result(self.query(sql))

    def fetch_one(self, sql: str) -> dict[str, Any] | None:
        rows = self.fetch_all(sql)
        return rows[0] if rows else None

    def execute(self, sql: str) -> dict[str, Any]:
        self._ensure_active()
        upper = sql.strip().upper()
        if upper.startswith("UPDATE"):
            ensure_where_clause(sql, "UPDATE")
        if upper.startswith("DELETE"):
            ensure_where_clause(sql, "DELETE")
        return self._conn.query(sql)

    def insert_and_get_row(self, insert_sql: str, fallback_select_sql: str | None = None) -> dict[str, Any]:
        result = self.query(insert_sql)
        row = result.get("row")
        if isinstance(row, dict) and row:
            return row
        if fallback_select_sql:
            found = self.fetch_one(fallback_select_sql)
            if found:
                return found
        return {"inserted": result.get("inserted", 1)}


class XmlForgeClient:
    def __init__(self, settings: Settings | None = None, pool: XmlForgeConnectionPool | None = None) -> None:
        self.settings = settings or get_settings()
        self.pool = pool or XmlForgeConnectionPool(self.settings)

    def query(
        self,
        sql: str,
        expected_version: int | None = None,
        table_key: str | None = None,
    ) -> dict[str, Any]:
        preview = sanitize_sensitive(sql.strip().replace("\n", " ")[:200])
        logger.debug("XMLForge QUERY", extra={"query_preview": preview})
        conn = self.pool.acquire()
        try:
            if expected_version is None and table_key is None:
                return conn.query(sql)
            with conn._lock:
                conn.ensure_connected()
                if conn.is_idle_expired():
                    conn._reconnect_and_auth()
                if not conn.session_token:
                    conn.auth()
                if self.settings.XMLFORGE_TCP_AUTO_USE_DATABASE and conn.database_selected is None:
                    conn.use_database()
                return conn._query_once(sql.strip(), expected_version, table_key)
        finally:
            self.pool.release(conn)

    def fetch_all(self, sql: str) -> list[dict[str, Any]]:
        return _rows_from_result(self.query(sql))

    def fetch_one(self, sql: str) -> dict[str, Any] | None:
        rows = self.fetch_all(sql)
        return rows[0] if rows else None

    def fetch_value(self, sql: str) -> Any | None:
        result = self.query(sql)
        if "count" in result:
            return result.get("count")
        rows = result.get("rows", [])
        if isinstance(rows, list) and rows and isinstance(rows[0], dict) and rows[0]:
            return next(iter(rows[0].values()))
        return None

    def count(self, table: str, where: str | None = None) -> int:
        _validate_identifier(table)
        sql = f"SELECT COUNT(*) FROM {table}"
        if where and where.strip():
            sql += f" WHERE {where.strip()}"
        sql += ";"
        return _count_from_result(self.query(sql))

    def execute(self, sql: str) -> dict[str, Any]:
        upper = sql.strip().upper()
        if upper.startswith("UPDATE"):
            ensure_where_clause(sql, "UPDATE")
        if upper.startswith("DELETE"):
            ensure_where_clause(sql, "DELETE")
        return self.query(sql)

    def insert(self, sql: str) -> dict[str, Any]:
        return self.query(sql)

    def update(self, sql: str) -> int:
        ensure_where_clause(sql, "UPDATE")
        result = self.query(sql)
        try:
            return int(result.get("updated", 0) or 0)
        except (TypeError, ValueError):
            return 0

    def delete(self, sql: str) -> int:
        ensure_where_clause(sql, "DELETE")
        result = self.query(sql)
        try:
            return int(result.get("deleted", 0) or 0)
        except (TypeError, ValueError):
            return 0

    def insert_and_get_row(self, insert_sql: str, fallback_select_sql: str | None = None) -> dict[str, Any]:
        result = self.query(insert_sql)
        row = result.get("row")
        if isinstance(row, dict) and row:
            return row
        if fallback_select_sql:
            found = self.fetch_one(fallback_select_sql)
            if found:
                return found
        return {"inserted": result.get("inserted", 1)}

    def ping(self) -> float:
        conn = self.pool.acquire()
        try:
            return conn.ping()
        finally:
            self.pool.release(conn)

    def check_health(self) -> dict[str, Any]:
        try:
            latency = self.ping()
            return {"status": "UP", "latency_ms": round(latency, 2)}
        except AppException as exc:
            return {"status": "DOWN", "error": exc.message, "code": exc.code}
        except Exception as exc:
            return {"status": "DOWN", "error": str(exc)}

    @contextlib.contextmanager
    def transaction(self) -> Iterator[XmlForgeTransaction]:
        conn = self.pool.acquire()
        tx = XmlForgeTransaction(conn)
        try:
            conn.query("BEGIN;")
            yield tx
            if tx._active:
                conn.query("COMMIT;")
                tx._active = False
        except Exception:
            if tx._active:
                try:
                    conn.query("ROLLBACK;")
                except Exception:
                    pass
                tx._active = False
            raise
        finally:
            self.pool.release(conn)

    def close(self) -> None:
        self.pool.close_all()

    async def aquery(self, sql: str) -> dict[str, Any]:
        return await asyncio.to_thread(self.query, sql)

    async def afetch_all(self, sql: str) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self.fetch_all, sql)

    async def afetch_one(self, sql: str) -> dict[str, Any] | None:
        return await asyncio.to_thread(self.fetch_one, sql)

    async def aexecute(self, sql: str) -> dict[str, Any]:
        return await asyncio.to_thread(self.execute, sql)

    async def acount(self, table: str, where: str | None = None) -> int:
        return await asyncio.to_thread(self.count, table, where)


_client_lock = threading.Lock()
_client_instance: XmlForgeClient | None = None


def get_client(settings: Settings | None = None) -> XmlForgeClient:
    global _client_instance
    if _client_instance is None:
        with _client_lock:
            if _client_instance is None:
                _client_instance = XmlForgeClient(settings=settings)
    return _client_instance


def reset_client() -> None:
    global _client_instance
    with _client_lock:
        if _client_instance is not None:
            try:
                _client_instance.close()
            except Exception:
                pass
            _client_instance = None
