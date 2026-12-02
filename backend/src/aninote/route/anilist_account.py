"""Connexion OAuth, état de session et déconnexion AniList."""

import logging
from secrets import token_urlsafe
from time import time

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse

from aninote.api_responses import ErrorResponse
from aninote.api_responses.anilist_api_responses import ANILIST_ERROR_RESPONSES
from aninote.clients.anilist import config
from aninote.clients.anilist.account import AniListAuthorizationError
from aninote.clients.anilist.errors import AniListSessionExpiredError
from aninote.models.anilist_account import AniListAccountStatus, StoredAniListSession, WatchingEntry
from aninote.storage.anilist_session import hash_session_cookie


router = APIRouter(prefix=config.ACCOUNT_API_PATH, tags=["Compte AniList"])
SESSION_COOKIE = "aninote_anilist_session"
STATE_COOKIE = "aninote_anilist_oauth"
HEADERS = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


class HideOAuthCallback(logging.Filter):
    """Uvicorn inclut la query string dans ses journaux d'accès."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        return not (isinstance(args, tuple) and len(args) == 5 and
                    str(args[2]).partition("?")[0] == f"{config.ACCOUNT_API_PATH}/callback")


def _return_to_page(result: str) -> RedirectResponse:
    return RedirectResponse(f"{config.ACCOUNT_PAGE}?connexion={result}", status_code=303, headers=HEADERS)


@router.get("/session", operation_id="get_anilist_account_session")
async def get_session(request: Request, response: Response) -> AniListAccountStatus:
    response.headers.update(HEADERS)
    if request.app.state.anilist_account is None:
        return AniListAccountStatus(login_url=None, account=None)
    session = request.app.state.anilist_session.load(request.cookies.get(SESSION_COOKIE))
    return AniListAccountStatus(
        login_url=f"{config.FRONTEND_ORIGIN}{config.ACCOUNT_API_PATH}/login",
        account=session.account if session else None,
    )


@router.get("/watching", operation_id="list_anilist_watching", responses={
    **ANILIST_ERROR_RESPONSES,
    status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse, "description": "Connexion AniList requise"},
})
async def list_watching(request: Request, response: Response) -> list[WatchingEntry]:
    response.headers.update(HEADERS)
    if request.app.state.anilist_account is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "La connexion AniList n’est pas configurée.",
                            headers=HEADERS)
    cookie = request.cookies.get(SESSION_COOKIE)
    store = request.app.state.anilist_session
    session = store.load(cookie)
    if session is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Reconnecte ton compte AniList pour consulter ta liste.",
                            headers=HEADERS)
    try:
        return await request.app.state.anilist.list_watching(session.account.id, session.access_token)
    except AniListSessionExpiredError as error:
        # Une nouvelle connexion a pu remplacer la session pendant l'appel réseau.
        if store.load(cookie) is not None:
            try:
                store.clear()
            except OSError:
                logging.getLogger(__name__).warning("Impossible de retirer la session AniList refusée.")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(error), headers=HEADERS) from None


@router.get("/login", operation_id="start_anilist_login", response_class=RedirectResponse, status_code=303)
async def login(request: Request) -> RedirectResponse:
    client = request.app.state.anilist_account
    if client is None:
        return _return_to_page("indisponible")
    url, state = client.start_login()
    response = RedirectResponse(url, status_code=303, headers=HEADERS)
    response.set_cookie(STATE_COOKIE, state, max_age=config.OAUTH_ATTEMPT_TTL, httponly=True,
                        path=f"{config.ACCOUNT_API_PATH}/callback")
    return response


@router.get("/callback", operation_id="finish_anilist_login", response_class=RedirectResponse, status_code=303)
async def callback(request: Request) -> RedirectResponse:
    client = request.app.state.anilist_account
    if client is None:
        return _return_to_page("indisponible")
    params = request.query_params
    if not client.consume_login(params.get("state"), request.cookies.get(STATE_COOKIE)):
        return _return_to_page("invalide")
    code = params.get("code")
    if params.get("error") or not code:
        response = _return_to_page("annulee")
    else:
        try:
            token, account = await client.exchange_code(code)
            cookie = token_urlsafe(32)
            request.app.state.anilist_session.save(StoredAniListSession(
                cookie_hash=hash_session_cookie(cookie), access_token=token.access_token,
                expires_at=time() + token.expires_in, account=account,
            ))
        except (AniListAuthorizationError, OSError):
            response = _return_to_page("echec")
        else:
            response = _return_to_page("ok")
            response.set_cookie(SESSION_COOKIE, cookie, max_age=token.expires_in, httponly=True,
                                path=config.ACCOUNT_API_PATH)
    response.delete_cookie(STATE_COOKIE, path=f"{config.ACCOUNT_API_PATH}/callback", httponly=True)
    return response


@router.post("/logout", operation_id="disconnect_anilist_account", status_code=204)
async def logout(request: Request) -> Response:
    if request.headers.get("origin") != config.FRONTEND_ORIGIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Origine de déconnexion non autorisée.", headers=HEADERS)
    store = request.app.state.anilist_session
    if request.app.state.anilist_account is not None and store.load(request.cookies.get(SESSION_COOKIE)):
        try:
            store.clear()
        except OSError:
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Impossible de retirer la session locale.",
                                headers=HEADERS) from None
    response = Response(status_code=204, headers=HEADERS)
    response.delete_cookie(SESSION_COOKIE, path=config.ACCOUNT_API_PATH, httponly=True)
    return response
