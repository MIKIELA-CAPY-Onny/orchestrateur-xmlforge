"""
app/core/config.py
==================
Configuration centralisée de l'application, chargée depuis les variables
d'environnement (fichier .env) via pydantic-settings.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Racine du projet (dossier contenant app/, xml/, scripts/, ...)
BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """Paramètres de configuration de l'Orchestrateur XMLForge."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ------------------------------------------------------------------
    # Application FastAPI & Interface Web
    # ------------------------------------------------------------------
    APP_NAME: str = "Orchestrateur XMLForge"
    APP_ENV: str = "development"
    APP_DEBUG: bool = True
    APP_HOST: str = "127.0.0.1"
    APP_PORT: int = 8000
    APP_SECRET_KEY: str = "change-me-to-a-long-random-secret-key-at-least-32-chars"
    SESSION_COOKIE_NAME: str = "orchestrator_session"
    SESSION_EXPIRE_MINUTES: int = 30
    API_KEY_HEADER_NAME: str = "X-API-Key"

    # Alias de compatibilité avec l'orchestrateur (ENVIRONMENT)
    ENVIRONMENT: str = "development"

    # ------------------------------------------------------------------
    # Connexion TCP / IP XMLForge (port 3307)
    # ------------------------------------------------------------------
    XMLFORGE_WEB_URL: str = "http://127.0.0.1:5000"
    XMLFORGE_DATABASE_ID: int = 1100
    XMLFORGE_TCP_HOST: str = "127.0.0.1"
    XMLFORGE_TCP_PORT: int = 3307
    XMLFORGE_TCP_USERNAME: str = ""
    XMLFORGE_TCP_PASSWORD: str = ""
    XMLFORGE_TCP_DATABASE: str = "Orchestrateur"
    XMLFORGE_TCP_ENCODING: str = "utf-8"
    XMLFORGE_TCP_TIMEOUT: float = 30.0
    XMLFORGE_TCP_IDLE_TIMEOUT_MINUTES: int = 30
    XMLFORGE_TCP_MAX_PAYLOAD_BYTES: int = 8388608
    XMLFORGE_TCP_POOL_MIN_SIZE: int = 1
    XMLFORGE_TCP_POOL_MAX_SIZE: int = 10
    XMLFORGE_TCP_AUTO_USE_DATABASE: bool = True

    # ------------------------------------------------------------------
    # Données XML, collections & requêtes XQuery
    # ------------------------------------------------------------------
    XML_COLLECTIONS_DIR: str = "./xml/collections"
    XQUERY_SCRIPTS_DIR: str = "./xml/xquery"
    XML_STRICT_VALIDATION: bool = True

    # ------------------------------------------------------------------
    # Moteur d'orchestration, routage, load balancing & retry
    # ------------------------------------------------------------------
    ORCHESTRATOR_DEFAULT_STEP_TIMEOUT_MS: int = 30000
    ORCHESTRATOR_MAX_CONCURRENT_STEPS: int = 10
    ORCHESTRATOR_DEFAULT_LB_POLICY: str = "ROUND_ROBIN"
    ORCHESTRATOR_DEFAULT_RETRY_MAX_ATTEMPTS: int = 3
    ORCHESTRATOR_HARD_RETRY_CEILING: int = 5
    ORCHESTRATOR_DEFAULT_RETRY_DELAY_MS: int = 1000
    ORCHESTRATOR_DEFAULT_RETRY_BACKOFF_FACTOR: float = 1.5
    ORCHESTRATOR_DEFAULT_SELECT_LIMIT: int = 100

    # ------------------------------------------------------------------
    # Adaptateurs SOAP / REST & microservices cibles
    # ------------------------------------------------------------------
    ADAPTER_HTTP_TIMEOUT_SECONDS: float = 15.0
    ADAPTER_SOAP_TIMEOUT_SECONDS: float = 20.0
    ADAPTER_VERIFY_TLS: bool = True
    MS_USERS_URL: str = "http://127.0.0.1:8081"
    MS_CATALOG_URL: str = "http://127.0.0.1:8082"
    MS_PAY_URL: str = "http://127.0.0.1:8083"

    # Aliases utilisés par les adaptateurs
    ADAPTER_HTTP_TIMEOUT: float = 15.0
    ADAPTER_SOAP_TIMEOUT: float = 20.0

    # ------------------------------------------------------------------
    # Supervision (health checks) & journalisation
    # ------------------------------------------------------------------
    HEALTH_CHECK_INTERVAL_SECONDS: int = 15
    HEALTH_CHECK_TIMEOUT_SECONDS: float = 3.0
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"
    AUDIT_LOG_ENABLED: bool = True

    # ------------------------------------------------------------------
    # Propriétés dérivées
    # ------------------------------------------------------------------

    @property
    def is_development(self) -> bool:
        return self.ENVIRONMENT.lower() in ("development", "dev", "local")

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() in ("production", "prod")

    @property
    def is_testing(self) -> bool:
        return self.ENVIRONMENT.lower() in ("testing", "test")


@lru_cache
def get_settings() -> Settings:
    """Restitue l'instance unique (mise en cache) des paramètres de l'application."""
    return Settings()
