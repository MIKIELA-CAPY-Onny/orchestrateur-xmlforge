"""
mock_microservices/ms_users/main.py
===================================
Microservice REST de démonstration : Gestion et vérification des utilisateurs.
Port par défaut : 8081
"""

from typing import Any, Optional

import uvicorn
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

app = FastAPI(
    title="Mock Microservice Users",
    description="Service REST de vérification et gestion des utilisateurs",
    version="1.0.0",
)

# Base de données en mémoire pour les tests
MOCK_USERS_DB = {
    1: {"id": 1, "username": "admin", "email": "admin@orchestrateur.local", "status": "ACTIVE", "tier": "PREMIUM"},
    101: {"id": 101, "username": "john_doe", "email": "john.doe@example.com", "status": "ACTIVE", "tier": "STANDARD"},
    102: {"id": 102, "username": "jane_smith", "email": "jane.smith@example.com", "status": "ACTIVE", "tier": "PREMIUM"},
    103: {"id": 103, "username": "inactive_user", "email": "inactive@example.com", "status": "SUSPENDED", "tier": "STANDARD"},
}


class VerifyUserRequest(BaseModel):
    user_id: Optional[int] = Field(None, description="Identifiant numérique de l'utilisateur")
    username: Optional[str] = Field(None, description="Nom d'utilisateur")


class VerifyUserResponse(BaseModel):
    valid: bool
    status: str
    user_id: int
    username: str
    email: str
    tier: str
    message: str


@app.get("/health", summary="Contrôle de santé")
def health_check() -> dict[str, str]:
    return {"status": "UP", "service": "ms_users", "protocol": "REST"}


@app.get("/api/users", summary="Lister les utilisateurs")
def list_users() -> list[dict[str, Any]]:
    return list(MOCK_USERS_DB.values())


@app.get("/api/users/{user_id}", summary="Obtenir un utilisateur par son identifiant")
def get_user(user_id: int) -> dict[str, Any]:
    user = MOCK_USERS_DB.get(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Utilisateur ID {user_id} introuvable.",
        )
    return user


@app.post("/api/users/verify", response_model=VerifyUserResponse, summary="Vérifier la validité d'un utilisateur")
def verify_user(payload: VerifyUserRequest) -> VerifyUserResponse:
    user = None
    if payload.user_id:
        user = MOCK_USERS_DB.get(payload.user_id)
    elif payload.username:
        user = next((u for u in MOCK_USERS_DB.values() if u["username"] == payload.username), None)
    else:
        # Fallback pour les tests génériques
        user = MOCK_USERS_DB.get(101)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Utilisateur non identifié dans le registre.",
        )

    if user["status"] != "ACTIVE":
        return VerifyUserResponse(
            valid=False,
            status=user["status"],
            user_id=user["id"],
            username=user["username"],
            email=user["email"],
            tier=user["tier"],
            message=f"Compte utilisateur non actif (Statut: {user['status']}).",
        )

    return VerifyUserResponse(
        valid=True,
        status="VERIFIED",
        user_id=user["id"],
        username=user["username"],
        email=user["email"],
        tier=user["tier"],
        message="Utilisateur valide et autorise pour les operations d'orchestration.",
    )


if __name__ == "__main__":
    uvicorn.run("mock_microservices.ms_users.main:app", host="0.0.0.0", port=8081, reload=False)