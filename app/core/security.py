"""
app/core/security.py
====================
Utilitaires de sécurité : hachage bcrypt des mots de passe, signature HMAC
des jetons de session, validation des emails, horodatages et masquage de
données sensibles dans les journaux.
"""

import base64
import hashlib
import hmac
import re
from datetime import datetime, timezone

from app.core.config import get_settings

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")

# Clés/valeurs à masquer dans les aperçus de requêtes journalisées
_SENSITIVE_KEYS = ("password", "secret", "token", "api_key", "api_secret", "authorization")

_MIN_PASSWORD_LENGTH = 8

_DB_TS_FORMAT = "%Y-%m-%d %H:%M:%S"


# ---------------------------------------------------------------------------
# Mots de passe (bcrypt via passlib)
# ---------------------------------------------------------------------------

def hash_password(password: str) -> str:
    """Hache un mot de passe en clair avec bcrypt."""
    from passlib.context import CryptContext

    context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    return context.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Vérifie un mot de passe en clair contre son empreinte bcrypt."""
    if not password_hash:
        return False
    try:
        from passlib.context import CryptContext

        context = CryptContext(schemes=["bcrypt"], deprecated="auto")
        return context.verify(plain_password, password_hash)
    except Exception:
        return False


def validate_password_policy(password: str) -> tuple[bool, str]:
    """
    Vérifie la politique de complexité : au moins 8 caractères,
    avec lettres ET chiffres. Renvoie (valide, message).
    """
    if not password or len(password) < _MIN_PASSWORD_LENGTH:
        return False, f"Le mot de passe doit contenir au moins {_MIN_PASSWORD_LENGTH} caracteres."
    if not re.search(r"[A-Za-z]", password):
        return False, "Le mot de passe doit contenir au moins une lettre."
    if not re.search(r"\d", password):
        return False, "Le mot de passe doit contenir au moins un chiffre."
    return True, "Mot de passe conforme."


# ---------------------------------------------------------------------------
# Signature HMAC des jetons de session
# ---------------------------------------------------------------------------

def sign_session_token(raw_token: str) -> str:
    """Appose une signature HMAC-SHA256 sur un jeton de session brut (token.signature)."""
    secret = get_settings().APP_SECRET_KEY.encode("utf-8")
    signature = hmac.new(secret, raw_token.encode("utf-8"), hashlib.sha256).hexdigest()
    raw_b64 = base64.urlsafe_b64encode(raw_token.encode("utf-8")).decode("ascii")
    return f"{raw_b64}.{signature}"


def extract_session_token(signed_token: str) -> str | None:
    """
    Vérifie la signature HMAC d'un jeton signé et restitue le jeton brut.
    Renvoie None si la signature est invalide ou le format incorrect.
    """
    try:
        raw_b64, signature = signed_token.rsplit(".", 1)
        raw_token = base64.urlsafe_b64decode(raw_b64.encode("ascii")).decode("utf-8")
    except Exception:
        return None

    secret = get_settings().APP_SECRET_KEY.encode("utf-8")
    expected = hmac.new(secret, raw_token.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return None
    return raw_token


# ---------------------------------------------------------------------------
# Validation d'adresse email
# ---------------------------------------------------------------------------

def is_valid_email(email: str) -> bool:
    """Vérifie le format syntaxique d'une adresse email."""
    return bool(email and _EMAIL_RE.match(email.strip()))


# ---------------------------------------------------------------------------
# Horodatages & temps
# ---------------------------------------------------------------------------

def utcnow() -> datetime:
    """Horodatage UTC actuel, naïf (compatible stockage base XMLForge)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_db_timestamp(dt: datetime | None) -> str | None:
    """Convertit un datetime en chaîne de caractères du format base de données."""
    if dt is None:
        return None
    return dt.strftime(_DB_TS_FORMAT)


def from_db_timestamp(value: str | datetime | None) -> datetime | None:
    """Convertit une chaîne d'horodatage de base de données en datetime Python."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    for fmt in (_DB_TS_FORMAT, "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S.%f"):
        try:
            return datetime.strptime(str(value), fmt)
        except (ValueError, TypeError):
            continue
    return None


# ---------------------------------------------------------------------------
# Masquage de données sensibles
# ---------------------------------------------------------------------------

def sanitize_sensitive(text: str) -> str:
    """Masque les valeurs des champs sensibles d'une requête SQL avant journalisation."""
    if not text:
        return text
    for key in _SENSITIVE_KEYS:
        pattern = re.compile(
            r"(" + key + r"[\w_]*\s*(?:=|IS)\s*)(?:'[^']*'|\"[^\"]*\")",
            re.IGNORECASE,
        )
        text = pattern.sub(r"\1'***'", text)
    return text
