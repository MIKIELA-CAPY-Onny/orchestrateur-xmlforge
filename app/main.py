"""
app/main.py
===========
Point d'entrée principal et assemblage de l'application FastAPI.
Configure le cycle de vie, les middlewares, la gestion des erreurs,
le montage des fichiers statiques et les routeurs API / Web.
"""

import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from app.adapters.http_adapter import get_http_adapter
from app.adapters.soap_adapter import get_soap_adapter
from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.exceptions import AppException
from app.core.logging_config import (
    configure_logging,
    get_logger,
    new_request_id,
    set_request_id,
)
from app.db.xmlforge_client import get_client, reset_client
from app.web.routes import web_router

settings = get_settings()
logger = get_logger("app.main")


# ---------------------------------------------------------------------------
# Gestionnaire du Cycle de Vie (Lifespan Startup / Shutdown)
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """
    Gestionnaire asynchrone du cycle de vie de l'application FastAPI.
    Initialise les ressources au démarrage et les libère proprement à l'arrêt.
    """
    # 1. Configuration du système de journalisation
    configure_logging(
        log_level=settings.LOG_LEVEL,
        log_format=settings.LOG_FORMAT,
    )
    logger.info(f"Demarrage de l'application [{settings.APP_NAME}] en environnement [{settings.ENVIRONMENT}].")

    # 2. Vérification de la connectivité TCP vers la base XMLForge
    try:
        client = get_client()
        health = client.check_health()
        if health.get("connected"):
            logger.info(
                f"Connexion TCP etablie avec succes vers XMLForge "
                f"[{settings.XMLFORGE_TCP_HOST}:{settings.XMLFORGE_TCP_PORT}] "
                f"(Base: {settings.XMLFORGE_TCP_DATABASE}, Latence: {health.get('latency_ms')}ms)."
            )
        else:
            logger.warning(
                f"Avertissement : Serveur XMLForge injoignable sur "
                f"{settings.XMLFORGE_TCP_HOST}:{settings.XMLFORGE_TCP_PORT}."
            )
    except Exception as exc:
        logger.error(f"Echec lors du test de connectivite XMLForge au demarrage : {exc}")

    yield

    # 3. Libération des ressources à l'extinction
    logger.info("Fermeture de l'application et liberation des ressources...")
    try:
        reset_client()
        await get_http_adapter().close()
        await get_soap_adapter().close()
        logger.info("Tous les pools de connexions (TCP, HTTP, SOAP) ont ete fermes avec succes.")
    except Exception as exc:
        logger.error(f"Erreur lors de la fermeture des ressources : {exc}")


# ---------------------------------------------------------------------------
# Middlewares Personnalisés
# ---------------------------------------------------------------------------

class RequestContextMiddleware(BaseHTTPMiddleware):
    """
    Middleware injectant un identifiant unique de requête (X-Request-ID)
    dans le contexte de journalisation et mesurant la durée de traitement.
    """

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        # Récupération ou génération de l'ID de requête
        request_id = request.headers.get("X-Request-ID") or new_request_id()
        set_request_id(request_id)

        start_time = time.perf_counter()

        response = await call_next(request)

        duration_ms = (time.perf_counter() - start_time) * 1000
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time-Ms"] = f"{duration_ms:.2f}"

        # Journalisation des requêtes API
        if request.url.path.startswith("/api/"):
            logger.info(
                f"[{request.method}] {request.url.path} -> Statut {response.status_code} "
                f"en {duration_ms:.2f}ms"
            )

        return response


# ---------------------------------------------------------------------------
# Fabrique d'Application FastAPI
# ---------------------------------------------------------------------------

def create_app() -> FastAPI:
    """Construit, configure et retourne l'application FastAPI."""
    application = FastAPI(
        title=settings.APP_NAME,
        description="Plateforme d'Orchestration de Microservices REST & SOAP avec SGBD XMLForge",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # 1. Configuration CORS
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.is_development else ["http://127.0.0.1:8000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 2. Middleware de contexte et de traçabilité
    application.add_middleware(RequestContextMiddleware)

    # 3. Gestionnaires d'Exceptions Globaux
    @application.exception_handler(AppException)
    async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
        logger.warning(f"AppException [{exc.code}] : {exc.message}")
        return JSONResponse(
            status_code=exc.status_code,
            content=exc.to_payload(),
        )

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"loc": list(err.get("loc", [])), "msg": err.get("msg"), "type": err.get("type")}
            for err in exc.errors()
        ]
        logger.warning(f"Erreur de validation de requete sur {request.url.path} : {errors}")
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": True,
                "code": "VALIDATION_ERROR",
                "message": "Les donnees de la requete sont invalides.",
                "details": errors,
            },
        )

    @application.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": True,
                "code": "HTTP_ERROR",
                "message": exc.detail,
                "status_code": exc.status_code,
            },
            headers=exc.headers,
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.critical(f"Erreur interne non geree sur [{request.method} {request.url.path}] : {exc}", exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": True,
                "code": "INTERNAL_SERVER_ERROR",
                "message": "Une erreur interne imprevue est survenue sur le serveur.",
            },
        )

    # 4. Montage des fichiers statiques
    static_dir = Path(__file__).parent / "web" / "static"
    if static_dir.exists():
        application.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    # 5. Inclusion des Routeurs
    application.include_router(api_v1_router, prefix="/api")
    application.include_router(web_router)

    return application


# Instance globale de l'application
app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=settings.is_development,
        log_level=settings.LOG_LEVEL.lower(),
    )