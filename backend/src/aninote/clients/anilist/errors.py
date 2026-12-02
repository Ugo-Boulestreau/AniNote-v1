"""Interprétation des erreurs HTTP et GraphQL d'AniList."""

from email.utils import parsedate_to_datetime
from http import HTTPStatus
from math import ceil
from time import monotonic, time
from typing import Never

import httpx

from aninote.clients.anilist import config


class AniListError(RuntimeError):
    status_code = HTTPStatus.BAD_GATEWAY

    def __init__(self, message: str, *, retry_after: int | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after
        self.http_attempts: int | None = None


class AnimeNotFoundError(AniListError):
    status_code = HTTPStatus.NOT_FOUND


class AniListSessionExpiredError(AniListError):
    status_code = HTTPStatus.UNAUTHORIZED

    def __init__(self) -> None:
        super().__init__("Reconnecte ton compte AniList pour consulter ta liste.")


class AniListUnavailableError(AniListError):
    status_code = HTTPStatus.SERVICE_UNAVAILABLE


class AniListRateLimitError(AniListUnavailableError):
    def __init__(self, paused_until: float) -> None:
        super().__init__(
            "Les appels à AniList sont temporairement suspendus.",
            retry_after=max(1, ceil(paused_until - monotonic())),
        )
        self.paused_until = paused_until


class RequestBudgetExhausted(RuntimeError):
    """Le budget local ne permet plus d’envoyer de requête."""


def integer_header(headers: httpx.Headers, name: str) -> int | None:
    value = headers.get(name, "").strip()
    if value.isascii() and value.isdecimal() and len(value) <= 12:
        return int(value)
    return None


def retry_delay(headers: httpx.Headers) -> float:
    now = time()
    retry_after = integer_header(headers, "Retry-After")
    raw_retry = headers.get("Retry-After")
    if retry_after is None and raw_retry is not None:
        try:
            retry_after = max(0, ceil(parsedate_to_datetime(raw_retry).timestamp() - now))
        except (ValueError, OverflowError, OSError):
            pass
    reset_at = integer_header(headers, "X-RateLimit-Reset")
    reset_delay = max(0.0, reset_at - now) if reset_at is not None else 0.0
    if retry_after is None and reset_delay == 0:
        return config.DEFAULT_RETRY_DELAY
    return max(1.0, retry_after or 0, reset_delay)


def raise_for_http_error(operation: str, response: httpx.Response, *, paused_until: float) -> None:
    status = response.status_code
    if status == HTTPStatus.TOO_MANY_REQUESTS:
        raise AniListRateLimitError(paused_until)
    if status == HTTPStatus.FORBIDDEN or status >= HTTPStatus.INTERNAL_SERVER_ERROR:
        if monotonic() < paused_until:
            raise AniListRateLimitError(paused_until)
        raise AniListUnavailableError("AniList est temporairement indisponible.")
    if status == HTTPStatus.NOT_FOUND and operation in config.SINGLE_ANIME_OPERATIONS:
        raise AnimeNotFoundError("Anime introuvable sur AniList.")
    if not response.is_success:
        raise AniListError("AniList a refusé la requête GraphQL.")


def raise_for_graphql_errors(
    operation: str, statuses: set[int | None], headers: httpx.Headers, *, paused_until: float,
) -> Never:
    if HTTPStatus.TOO_MANY_REQUESTS in statuses:
        raise AniListRateLimitError(max(paused_until, monotonic() + retry_delay(headers)))
    if HTTPStatus.FORBIDDEN in statuses or statuses & config.RETRYABLE_STATUS_CODES:
        raise AniListUnavailableError("AniList est temporairement indisponible.")
    if operation in config.SINGLE_ANIME_OPERATIONS and statuses == {HTTPStatus.NOT_FOUND}:
        raise AnimeNotFoundError("Anime introuvable sur AniList.")
    raise AniListError("AniList a signalé une erreur GraphQL.")
