"""Requêtes GraphQL AniList avec réutilisation du cache et contrôle du débit."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from http import HTTPStatus
import json
from time import monotonic

import httpx
from pydantic import BaseModel, Field, ValidationError

from aninote.clients.anilist import config, errors
from aninote.clients.anilist.cache import AniListCache
from aninote.clients.anilist.queries import DETAIL_QUERY, RELATIONS_BATCH_QUERY, RELATIONS_QUERY, SEARCH_QUERY, WATCHING_QUERY
from aninote.clients.base import ClientBase
from aninote.models.anilist import AnimeDetail, AnimeRelations, AnimeRelationsPage, AnimeSearchPage, SEARCH_PAGE_SIZE
from aninote.models.anilist_account import WatchingEntry, WatchingPage


GraphQLVariables = dict[str, str | int | list[int]]


@dataclass
class RequestBudget:
    limit: int
    attempts: int = field(default=0, init=False)


@dataclass
class RelationsBatch:
    entries: dict[int, AnimeRelations]
    error: errors.AniListError | errors.RequestBudgetExhausted | None = None


def _cache_key(operation: str, variables: GraphQLVariables) -> str:
    # Fiche v4 : les affiches ne sont conservées que dans le cache de recherche.
    version = {"search": 3, "anime": 4}.get(operation, 1)
    return json.dumps([version, operation, variables], sort_keys=True)


class _GraphQLError(BaseModel):
    status: int | None = None
    message: str | None = None


class _GraphQLResponse(BaseModel):
    data: dict[str, object] | None = None
    errors: list[_GraphQLError] = Field(default_factory=list)


class AniListClient(ClientBase):
    def __init__(self, http: httpx.AsyncClient, cache: AniListCache) -> None:
        super().__init__(cache, provider="AniList")
        self._http = http
        self._last_request_at = float("-inf")
        self._paused_until = 0.0
        self._request_interval = config.MIN_REQUEST_INTERVAL

    async def search(self, term: str, page: int) -> AnimeSearchPage:
        return await self._request(
            "search", SEARCH_QUERY, {"search": term, "page": page, "perPage": SEARCH_PAGE_SIZE},
            AnimeSearchPage, config.SEARCH_TTL,
        )

    async def list_watching(self, user_id: int, access_token: str) -> list[WatchingEntry]:
        entries: dict[int, WatchingEntry] = {}
        for page in range(1, config.WATCHING_MAX_PAGES + 1):
            result = await self._fetch_model(
                "watching", WATCHING_QUERY, {"userId": user_id, "page": page, "perPage": config.WATCHING_PAGE_SIZE},
                WatchingPage, budget=None, access_token=access_token,
            )
            if result.page_info.current_page != page:
                raise errors.AniListError("La pagination de la liste AniList est incohérente.")
            for entry in result.entries:
                if entry is not None and entry.anime is not None and entry.anime.anilist_id not in entries:
                    entries[entry.anime.anilist_id] = WatchingEntry(anime=entry.anime, progress=entry.progress)
            if not result.page_info.has_next_page:
                return list(entries.values())
        raise errors.AniListError("La liste dépasse la limite de pagination AniList.")

    async def detail(self, anilist_id: int, *, refresh: bool = False) -> AnimeDetail:
        return await self._request(
            "anime", DETAIL_QUERY, {"id": anilist_id}, AnimeDetail, config.DETAIL_TTL,
            refresh=refresh, cache_exclude={"cover_image"},
        )

    async def relations(self, anilist_id: int, *, budget: RequestBudget | None = None) -> AnimeRelations:
        return await self._request(
            "relations", RELATIONS_QUERY, {"id": anilist_id}, AnimeRelations, config.DETAIL_TTL,
            budget=budget, cache_exclude={"cover_image"},
        )

    async def relations_batch(self, anilist_ids: Sequence[int], *, budget: RequestBudget) -> RelationsBatch:
        """Recharge les relations manquantes et conserve les entrées déjà en cache en cas d’échec."""
        keys = {anime_id: _cache_key("relations", {"id": anime_id}) for anime_id in anilist_ids}
        if len(keys) > config.RELATIONS_BATCH_SIZE:
            raise ValueError("Le lot de relations AniList est trop grand.")

        entries: dict[int, AnimeRelations] = {}
        for anime_id, key in keys.items():
            cached = await self._read_cache(key, "relations", AnimeRelations)
            if cached is not None:
                entries[anime_id] = cached

        missing = [anime_id for anime_id in keys if anime_id not in entries]
        if not missing:
            return RelationsBatch(entries)

        try:
            page = await self._fetch_model(
                "relations_batch", RELATIONS_BATCH_QUERY, {"ids": missing, "perPage": len(missing)},
                AnimeRelationsPage, budget=budget,
            )
        except (errors.AniListError, errors.RequestBudgetExhausted) as error:
            return RelationsBatch(entries, error)

        for entry in page.entries:
            if entry.anilist_id in missing:
                entries[entry.anilist_id] = entry
                await self._write_cache(
                    keys[entry.anilist_id], "relations", entry, config.DETAIL_TTL, exclude={"cover_image"},
                )
        return RelationsBatch(entries)

    async def _request[Result: BaseModel](
        self, operation: str, query: str, variables: GraphQLVariables, model: type[Result], ttl: int,
        *, budget: RequestBudget | None = None, refresh: bool = False, cache_exclude: set[str] | None = None,
    ) -> Result:
        async def fetch() -> Result:
            return await self._fetch_model(operation, query, variables, model, budget=budget)

        key = _cache_key(operation, variables)
        return await self._get(
            key=key, operation=operation, model=model, ttl=ttl, fetch=fetch,
            refresh=refresh, cache_exclude=cache_exclude,
        )

    async def _fetch_model[Result: BaseModel](
        self, operation: str, query: str, variables: GraphQLVariables, model: type[Result],
        *, budget: RequestBudget | None, access_token: str | None = None,
    ) -> Result:
        payload = await self._query(operation, query, variables, budget=budget, access_token=access_token)
        try:
            return model.model_validate(payload)
        except ValidationError as error:
            raise errors.AniListError("Les métadonnées reçues d’AniList sont incomplètes ou invalides.") from error

    async def _query(
        self, operation: str, query: str, variables: GraphQLVariables, *, budget: RequestBudget | None,
        access_token: str | None,
    ) -> object:
        for attempt in range(1, config.MAX_REQUEST_ATTEMPTS + 1):
            try:
                response = await self._post(operation, query, variables, attempt, budget=budget, access_token=access_token)
            except (httpx.TransportError, TimeoutError) as error:
                if attempt == config.MAX_REQUEST_ATTEMPTS:
                    raise errors.AniListUnavailableError("Impossible de joindre AniList.") from error
                continue
            if (
                attempt < config.MAX_REQUEST_ATTEMPTS
                and response.status_code in config.RETRYABLE_STATUS_CODES
                and monotonic() >= self._paused_until
            ):
                continue
            try:
                return self._extract_data(operation, response, authenticated=access_token is not None)
            except errors.AniListRateLimitError as error:
                self._paused_until = error.paused_until
                raise
        raise RuntimeError("Aucune tentative AniList n'a abouti.")

    def _extract_data(self, operation: str, response: httpx.Response, *, authenticated: bool = False) -> object:
        if authenticated and response.status_code == HTTPStatus.UNAUTHORIZED:
            raise errors.AniListSessionExpiredError
        check_token_error = authenticated and response.status_code == HTTPStatus.BAD_REQUEST
        if not check_token_error:
            errors.raise_for_http_error(operation, response, paused_until=self._paused_until)
        try:
            payload = _GraphQLResponse.model_validate_json(response.content)
        except ValidationError as error:
            raise errors.AniListError("AniList a renvoyé une réponse GraphQL invalide.") from error
        if authenticated and any(
            error.status == HTTPStatus.UNAUTHORIZED or (error.message or "").strip().rstrip(".").casefold() == "invalid token"
            for error in payload.errors
        ):
            raise errors.AniListSessionExpiredError
        if check_token_error:
            errors.raise_for_http_error(operation, response, paused_until=self._paused_until)
        if payload.errors:
            errors.raise_for_graphql_errors(
                operation,
                {error.status for error in payload.errors},
                response.headers,
                paused_until=self._paused_until,
            )
        if payload.data is None or operation not in payload.data:
            raise errors.AniListError("La réponse d’AniList ne contient pas les données attendues.")
        result = payload.data[operation]
        if result is None and operation in config.SINGLE_ANIME_OPERATIONS:
            raise errors.AnimeNotFoundError("Anime introuvable sur AniList.")
        return result

    async def _post(
        self, operation: str, query: str, variables: GraphQLVariables, attempt: int, *, budget: RequestBudget | None,
        access_token: str | None,
    ) -> httpx.Response:
        while True:
            if budget is not None and budget.attempts >= budget.limit:
                raise errors.RequestBudgetExhausted("Le budget de requêtes AniList est épuisé.")
            started = monotonic()
            if started < self._paused_until:
                raise errors.AniListRateLimitError(self._paused_until)
            delay = self._last_request_at + self._request_interval - started
            if delay <= 0:
                break
            await asyncio.sleep(delay)
        # Enregistrer le départ avant de céder la main à une autre tâche.
        self._last_request_at = started
        if budget is not None:
            budget.attempts += 1

        try:
            async with asyncio.timeout(config.REQUEST_TIMEOUT):
                response = await self._http.post(
                    config.ANILIST_URL, json={"query": query, "variables": variables},
                    headers={"Authorization": f"Bearer {access_token}"} if access_token is not None else None,
                )
        except (httpx.TransportError, TimeoutError) as error:
            self._logger.info("AniList HTTP operation=%s attempt=%d error=%s", operation, attempt, type(error).__name__)
            raise
        except httpx.DecodingError as error:
            self._logger.info("AniList HTTP operation=%s attempt=%d error=DecodingError", operation, attempt)
            raise errors.AniListError("AniList a renvoyé une réponse HTTP illisible.") from error

        headers = response.headers
        limit = errors.integer_header(headers, "X-RateLimit-Limit")
        remaining = errors.integer_header(headers, "X-RateLimit-Remaining")
        if limit:
            self._request_interval = max(config.MIN_REQUEST_INTERVAL, 60 / limit)
        self._logger.info(
            "AniList HTTP operation=%s attempt=%d status=%d remaining=%s",
            operation, attempt, response.status_code, remaining,
        )
        if response.status_code == HTTPStatus.TOO_MANY_REQUESTS or remaining == 0 or (
            response.status_code in config.RETRYABLE_STATUS_CODES and "Retry-After" in headers
        ):
            self._paused_until = max(self._paused_until, monotonic() + errors.retry_delay(headers))
        return response
