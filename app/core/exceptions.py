"""
app/core/exceptions.py
======================
Hiérarchie complète des exceptions métier de l'Orchestrateur.
Chaque exception porte un code stable, un statut HTTP et sérialisable en JSON.
"""

from typing import Any, Optional


class AppException(Exception):
    """Exception de base de l'application : code métier + statut HTTP + message."""

    status_code: int = 500
    code: str = "INTERNAL_ERROR"

    def __init__(
        self,
        message: str = "Une erreur interne est survenue.",
        details: Optional[dict[str, Any]] = None,
        error_code: Optional[str] = None,
    ):
        super().__init__(message)
        self.message = message
        self.details = details or {}
        if error_code:
            self.code = error_code

    def to_payload(self) -> dict[str, Any]:
        """Sérialise l'exception en charge utile JSON exploitable par l'API."""
        payload: dict[str, Any] = {
            "error": True,
            "code": self.code,
            "message": self.message,
            "status_code": self.status_code,
        }
        if self.details:
            payload["details"] = self.details
        return payload


# ---------------------------------------------------------------------------
# Validation & Ressources
# ---------------------------------------------------------------------------

class ValidationError(AppException):
    status_code = 422
    code = "VALIDATION_ERROR"


class FlowValidationError(ValidationError):
    code = "FLOW_VALIDATION_ERROR"


class NotFoundError(AppException):
    status_code = 404
    code = "NOT_FOUND"


class ConflictError(AppException):
    status_code = 409
    code = "CONFLICT"


# ---------------------------------------------------------------------------
# Authentification & Autorisation
# ---------------------------------------------------------------------------

class AuthenticationError(AppException):
    status_code = 401
    code = "AUTHENTICATION_ERROR"


class PermissionDeniedError(AppException):
    status_code = 403
    code = "PERMISSION_DENIED"


class SessionExpiredError(AuthenticationError):
    code = "SESSION_EXPIRED"


# ---------------------------------------------------------------------------
# Orchestration & Adaptateurs réseau
# ---------------------------------------------------------------------------

class OrchestrationError(AppException):
    status_code = 500
    code = "ORCHESTRATION_ERROR"


class AdapterError(AppException):
    status_code = 502
    code = "ADAPTER_ERROR"


class RestAdapterError(AdapterError):
    code = "REST_ADAPTER_ERROR"

    def __init__(
        self,
        message: str = "Erreur de l'adaptateur REST.",
        http_status: Optional[int] = None,
        response_body: Optional[str] = None,
        details: Optional[dict[str, Any]] = None,
    ):
        merged = dict(details or {})
        if http_status is not None:
            merged["http_status"] = http_status
        if response_body is not None:
            merged["response_body"] = response_body[:500]
        super().__init__(message, details=merged)


class SoapAdapterError(AdapterError):
    code = "SOAP_ADAPTER_ERROR"


class SoapFaultError(SoapAdapterError):
    status_code = 502
    code = "SOAP_FAULT"

    def __init__(self, fault_code: str, fault_string: str, detail: Optional[str] = None):
        super().__init__(f"Faute SOAP [{fault_code}] : {fault_string}")
        self.fault_code = fault_code
        self.fault_string = fault_string
        self.details = {"fault_code": fault_code, "fault_string": fault_string, "detail": detail}


class TimeoutError(AppException):
    status_code = 504
    code = "TIMEOUT_ERROR"


# ---------------------------------------------------------------------------
# Base de données XMLForge
# ---------------------------------------------------------------------------

class XmlForgeError(AppException):
    status_code = 503
    code = "XMLFORGE_ERROR"


class XmlForgeConnectionError(XmlForgeError):
    code = "XMLFORGE_CONNECTION_ERROR"


class XmlForgeQueryError(XmlForgeError):
    code = "XMLFORGE_QUERY_ERROR"


class XmlForgeAuthError(XmlForgeConnectionError):
    code = "XMLFORGE_AUTH_ERROR"


# ---------------------------------------------------------------------------
# Traduction des codes d'erreur renvoyés par le serveur XMLForge
# ---------------------------------------------------------------------------

_ERROR_CODE_MAP: dict[str, tuple[type[AppException], str]] = {
    "AUTH_FAILED": (XmlForgeAuthError, "Authentification XMLForge refusee."),
    "DATABASE_NOT_SELECTED": (XmlForgeQueryError, "Aucune base de donnees selectionnee."),
    "DATABASE_NOT_FOUND": (XmlForgeQueryError, "Base de donnees XMLForge introuvable."),
    "TABLE_NOT_FOUND": (XmlForgeQueryError, "Table XMLForge introuvable."),
    "SYNTAX_ERROR": (XmlForgeQueryError, "Erreur de syntaxe dans la requete."),
    "VALIDATION_ERROR": (ValidationError, "Requete refusee par XMLForge."),
    "LOCKED": (XmlForgeQueryError, "Ressource verrouillee par une autre transaction."),
    "VERSION_CONFLICT": (ConflictError, "Conflit de version optimistic locking."),
    "PAYLOAD_TOO_LARGE": (XmlForgeQueryError, "Charge utile XMLForge trop volumineuse."),
    "UNAUTHORIZED": (XmlForgeAuthError, "Session XMLForge invalide ou expiree."),
    "FORBIDDEN": (XmlForgeAuthError, "Action interdite par le serveur XMLForge."),
}


def xmlforge_exception_from_error_code(
    error_code: Optional[str],
    message: str,
    details: Optional[dict[str, Any]] = None,
) -> AppException:
    """Fabrique l'exception métier correspondant au code d'erreur du serveur XMLForge."""
    if error_code and error_code in _ERROR_CODE_MAP:
        exc_cls, default_msg = _ERROR_CODE_MAP[error_code]
        return exc_cls(message or default_msg, details=details, error_code=error_code)
    return XmlForgeQueryError(message or "Erreur XMLForge inconnue.", details=details)
