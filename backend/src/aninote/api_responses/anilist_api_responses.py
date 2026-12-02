"""Réponses d'erreur OpenAPI des routes AniList."""

from fastapi import status
from pydantic import NonNegativeInt

from aninote.api_responses import ErrorResponse


class AnimeExplorationErrorResponse(ErrorResponse):
    http_attempts: NonNegativeInt


ANILIST_ERROR_RESPONSES = {
    status.HTTP_502_BAD_GATEWAY: {"model": ErrorResponse, "description": "Réponse AniList invalide"},
    status.HTTP_503_SERVICE_UNAVAILABLE: {
        "model": ErrorResponse,
        "description": "AniList indisponible ou quota atteint",
        "headers": {
            "Retry-After": {
                "schema": {"type": "integer", "minimum": 1},
                "description": "Délai en secondes avant une nouvelle tentative, lorsque connu.",
            },
        },
    },
}

ANIME_EXPLORATION_ERROR_RESPONSES = {
    **{
        code: {**response, "model": AnimeExplorationErrorResponse}
        for code, response in ANILIST_ERROR_RESPONSES.items()
    },
    status.HTTP_404_NOT_FOUND: {
        "model": AnimeExplorationErrorResponse, "description": "Anime introuvable sur AniList",
    },
}
