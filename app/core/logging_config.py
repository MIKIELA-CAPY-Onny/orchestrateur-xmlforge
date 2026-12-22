"""
app/core/logging_config.py
==========================
Configuration de la journalisation structurée (JSON ou console),
corrélation par identifiant de requête et journal d'audit dédié.
"""

import json
import logging
import sys
from contextvars import ContextVar
from typing import Any, Optional

# Contexte de corrélation : identifiant de requête propagé par le middleware
_request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")

# Filtres de clés sensibles appliqués aux messages avant écriture
SENSITIVE_LOG_KEYS = ("password", "secret", "api_key", "api_secret", "token")


class RequestIdFilter(logging.Filter):
    """Injecte l'identifiant de requête courant dans chaque enregistrement de log."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _request_id_ctx.get()
        return True


class SensitiveDataFilter(logging.Filter):
    """Masque les fragments sensibles (mots de passe, secrets) des messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        lowered = msg.lower()
        for key in SENSITIVE_LOG_KEYS:
            if key in lowered and ("=" in msg or ":" in msg):
                record.msg = _mask_line(msg)
                record.args = None
                break
        return True


def _mask_line(msg: str) -> str:
    import re

    for key in SENSITIVE_LOG_KEYS:
        msg = re.sub(
            r"(" + key + r"[\w_]*\s*[:=]\s*)(?:'[^']*'|\"[^\"]*\"|\S+)",
            r"\1***",
            msg,
            flags=re.IGNORECASE,
        )
    return msg


class JsonFormatter(logging.Formatter):
    """Formateur de journaux au format JSON structuré (une ligne par événement)."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
        }
        # Extraits supplémentaires passés via extra={...}
        for key, value in record.__dict__.items():
            if key not in (
                "name", "msg", "args", "levelname", "levelno", "pathname",
                "filename", "module", "exc_info", "exc_text", "stack_info",
                "lineno", "funcName", "created", "msecs", "relativeCreated",
                "thread", "threadName", "processName", "process", "taskName",
                "request_id", "message",
            ) and not key.startswith("_"):
                try:
                    json.dumps(value)
                    payload[key] = value
                except (TypeError, ValueError):
                    payload[key] = str(value)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(log_level: str = "INFO", log_format: str = "json") -> None:
    """
    Configure le système de journalisation racine de l'application.
    Deux formats disponibles : 'json' (production) et 'console' (développement).
    """
    root = logging.getLogger()
    root.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    for handler in list(root.handlers):
        root.removeHandler(handler)

    handler = logging.StreamHandler(sys.stdout)
    if log_format.lower() == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s | %(levelname)-8s | %(request_id)s | %(name)s | %(message)s"
            )
        )
    handler.addFilter(RequestIdFilter())
    handler.addFilter(SensitiveDataFilter())
    root.addHandler(handler)

    # Réduction du bruit des librairies tierces
    for noisy in ("httpx", "httpcore", "uvicorn.access"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Restitue un logger enfant avec les filtres de corrélation et de masquage."""
    logger = logging.getLogger(name)
    if not any(isinstance(f, RequestIdFilter) for f in logger.filters):
        logger.addFilter(RequestIdFilter())
        logger.addFilter(SensitiveDataFilter())
    return logger


def set_request_id(request_id: str) -> None:
    """Définit l'identifiant de requête courant dans le contexte d'exécution."""
    _request_id_ctx.set(request_id)


def new_request_id() -> str:
    """Génère un identifiant de requête unique court (préfixé req-)."""
    import uuid

    return f"req-{uuid.uuid4().hex[:12]}"


def audit_log(
    action: str,
    resource_type: str,
    resource_id: Optional[int] = None,
    user_id: Optional[int] = None,
    details: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> None:
    """Émet une entrée structurée dans le journal d'audit applicatif."""
    logger = get_logger("app.audit")
    logger.info(
        f"AUDIT | action={action} | resource={resource_type}#{resource_id} | "
        f"user={user_id} | ip={ip_address} | {details or ''}",
        extra={
            "audit": True,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "user_id": user_id,
            "ip_address": ip_address,
        },
    )
