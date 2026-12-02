"""Routes de vérification de l'application."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel


router = APIRouter(tags=["system"])


class HealthResponse(BaseModel):
    """Réponse indiquant que l'API est en cours d'exécution."""

    status: Literal["ok"]


@router.get(
    "/health",
    summary="Vérifier que l'API répond",
    operation_id="get_health",
)
async def health() -> HealthResponse:
    """Vérifie uniquement que l'API répond, sans solliciter de service externe."""
    return HealthResponse(status="ok")
