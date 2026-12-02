"""Paramètres du client AniList. Les durées sont en secondes."""

from http import HTTPStatus


ANILIST_URL = "https://graphql.anilist.co"
AUTHORIZE_URL = "https://anilist.co/api/v2/oauth/authorize"
TOKEN_URL = "https://anilist.co/api/v2/oauth/token"
ACCOUNT_API_PATH = "/api/anilist/account"
FRONTEND_ORIGIN = "http://127.0.0.1:3000"
ACCOUNT_PAGE = f"{FRONTEND_ORIGIN}/dossiers/import-anilist"
CALLBACK_URL = f"{FRONTEND_ORIGIN}{ACCOUNT_API_PATH}/callback"
OAUTH_ATTEMPT_TTL = 10 * 60
WATCHING_PAGE_SIZE = 50
WATCHING_MAX_PAGES = 100  # Page AniList est limité à 5 000 entrées.
SEARCH_TTL = 2 * 60 * 60
DETAIL_TTL = 24 * 60 * 60
RELATIONS_BATCH_SIZE = 10
SINGLE_ANIME_OPERATIONS = frozenset({"anime", "relations"})
MIN_REQUEST_INTERVAL = 2.1
REQUEST_TIMEOUT = 8.0
MAX_REQUEST_ATTEMPTS = 2
DEFAULT_RETRY_DELAY = 60.0
RETRYABLE_STATUS_CODES = {
    HTTPStatus.INTERNAL_SERVER_ERROR,
    HTTPStatus.BAD_GATEWAY,
    HTTPStatus.SERVICE_UNAVAILABLE,
    HTTPStatus.GATEWAY_TIMEOUT,
}
