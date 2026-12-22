"""
mock_microservices/ms_catalog/main.py
=====================================
Microservice REST de démonstration : Catalogue et réservation de stock.
Port par défaut : 8082
"""

from typing import Any, Optional

import uvicorn
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

app = FastAPI(
    title="Mock Microservice Catalog",
    description="Service REST de gestion de catalogue et réservation d'articles",
    version="1.0.0",
)

# Stock d'articles en mémoire
MOCK_CATALOG_DB = {
    "ITM-9001": {"item_id": "ITM-9001", "name": "Serveur Rack XMLForge Pro", "price": 1499.99, "stock": 15, "category": "Hardware"},
    "ITM-9002": {"item_id": "ITM-9002", "name": "Licence Orchestrateur Entreprise", "price": 499.00, "stock": 100, "category": "Software"},
    "ITM-9003": {"item_id": "ITM-9003", "name": "Support Technique 24/7 Annuel", "price": 250.00, "stock": 50, "category": "Service"},
}


class ReserveItemRequest(BaseModel):
    item_id: str = Field(..., description="Référence de l'article")
    quantity: int = Field(1, ge=1, le=100, description="Quantité demandée")
    user_id: Optional[int] = Field(None, description="Identifiant de l'acheteur")


class ReserveItemResponse(BaseModel):
    reserved: bool
    status: str
    item_id: str
    item_name: str
    unit_price: float
    total_amount: float
    quantity_reserved: int
    reservation_token: str
    message: str


@app.get("/health", summary="Contrôle de santé")
def health_check() -> dict[str, str]:
    return {"status": "UP", "service": "ms_catalog", "protocol": "REST"}


@app.get("/api/catalog/items", summary="Lister les articles du catalogue")
def list_items() -> list[dict[str, Any]]:
    return list(MOCK_CATALOG_DB.values())


@app.get("/api/catalog/items/{item_id}", summary="Obtenir le détail d'un article")
def get_item(item_id: str) -> dict[str, Any]:
    item = MOCK_CATALOG_DB.get(item_id.upper())
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Article '{item_id}' non référencé au catalogue.",
        )
    return item


@app.post("/api/catalog/reserve", response_model=ReserveItemResponse, summary="Réserver un article en stock")
def reserve_item(payload: ReserveItemRequest) -> ReserveItemResponse:
    item_key = payload.item_id.upper()
    item = MOCK_CATALOG_DB.get(item_key)

    if not item:
        # Fallback pour tolérer les identifiants génériques de test
        item = MOCK_CATALOG_DB["ITM-9001"]

    if item["stock"] < payload.quantity:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Stock insuffisant pour l'article {item['item_id']} (Disponible: {item['stock']}, Demandé: {payload.quantity}).",
        )

    # Décrémentation du stock simulée
    item["stock"] -= payload.quantity
    total = round(item["price"] * payload.quantity, 2)
    token = f"RESV-{item['item_id']}-{payload.quantity}-OK"

    return ReserveItemResponse(
        reserved=True,
        status="RESERVED",
        item_id=item["item_id"],
        item_name=item["name"],
        unit_price=item["price"],
        total_amount=total,
        quantity_reserved=payload.quantity,
        reservation_token=token,
        message="Stock réserve avec succes pour le flux d'orchestration.",
    )


if __name__ == "__main__":
    uvicorn.run("mock_microservices.ms_catalog.main:app", host="0.0.0.0", port=8082, reload=False)