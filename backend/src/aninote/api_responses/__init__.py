"""Modèles communs des réponses de l'API locale."""

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    detail: str
