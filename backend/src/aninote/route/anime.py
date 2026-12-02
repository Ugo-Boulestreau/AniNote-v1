"""Recherche, fiches et exploration des relations du catalogue AniList."""

from typing import Annotated

from fastapi import APIRouter, Query, Request, status

from aninote.api_responses import ErrorResponse
from aninote.api_responses.anilist_api_responses import ANILIST_ERROR_RESPONSES, ANIME_EXPLORATION_ERROR_RESPONSES
from aninote.clients.anilist.client import AniListClient
from aninote.models.anime.anime_exploration import AnimeExploration
from aninote.models.anilist import AniListInt, AnimeDetail, AnimeSearchPage, AnimeSearchTerm
from aninote.services.anime_exploration import explore_relations
from aninote.services.config import AnimeExplorationConfig


router = APIRouter(prefix="/anime", tags=["anime"])


@router.get(
    "/search",
    summary="Chercher des anime sur AniList",
    operation_id="search_anime",
    responses=ANILIST_ERROR_RESPONSES,
)
async def search_anime(request: Request, q: AnimeSearchTerm, page: AniListInt = 1) -> AnimeSearchPage:
    client: AniListClient = request.app.state.anilist
    return await client.search(q, page)


@router.get(
    "/{anilist_id}",
    summary="Lire la fiche AniList d'un anime",
    operation_id="get_anime",
    responses={
        **ANILIST_ERROR_RESPONSES,
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Anime introuvable sur AniList"},
    },
)
async def get_anime(request: Request, anilist_id: AniListInt) -> AnimeDetail:
    client: AniListClient = request.app.state.anilist
    return await client.detail(anilist_id)


@router.get(
    "/{anilist_id}/relations",
    summary="Explorer les relations d'un anime",
    operation_id="explore_anime_relations",
    responses=ANIME_EXPLORATION_ERROR_RESPONSES,
)
async def explore_anime_relations(
    request: Request,
    anilist_id: AniListInt,
    exclude: Annotated[list[str] | None, Query(
        description="Types de liens à exclure. Répétable. Par défaut CHARACTER. Une valeur vide désactive le filtre.",
    )] = None,
) -> AnimeExploration:
    client: AniListClient = request.app.state.anilist
    excluded = AnimeExplorationConfig.DEFAULT_EXCLUDED_RELATION_TYPES
    if exclude is not None:
        excluded = frozenset(relation.strip().upper() for relation in exclude if relation.strip())
    return await explore_relations(client, anilist_id, excluded_relation_types=excluded)
