"""Échange du code OAuth et identification du compte AniList."""

from dataclasses import dataclass, field
import os
from secrets import compare_digest, token_urlsafe
from time import monotonic
from typing import Self
from urllib.parse import urlencode

import httpx

from aninote.clients.anilist import config
from aninote.clients.anilist.queries import VIEWER_QUERY
from aninote.models.anilist_account import AniListAccount, AniListTokenResponse


@dataclass(frozen=True)
class AniListOAuthSettings:
    client_id: str
    client_secret: str = field(repr=False)

    @classmethod
    def from_environment(cls) -> Self | None:
        client_id = os.environ.get("ANINOTE_ANILIST_CLIENT_ID", "").strip()
        secret = os.environ.get("ANINOTE_ANILIST_CLIENT_SECRET", "").strip()
        return cls(client_id, secret) if os.name == "nt" and client_id and secret else None


class AniListAuthorizationError(RuntimeError):
    """Échec du fournisseur dont le détail privé ne doit pas être renvoyé à l'interface."""


class AniListAccountClient:
    def __init__(self, http: httpx.AsyncClient, settings: AniListOAuthSettings) -> None:
        self.http = http
        self.settings = settings
        self.pending_state: tuple[str, float] | None = None

    def start_login(self) -> tuple[str, str]:
        state = token_urlsafe(32)
        self.pending_state = (state, monotonic() + config.OAUTH_ATTEMPT_TTL)
        query = urlencode({
            "client_id": self.settings.client_id, "redirect_uri": config.CALLBACK_URL,
            "response_type": "code", "state": state,
        })
        return f"{config.AUTHORIZE_URL}?{query}", state

    def consume_login(self, state: str | None, cookie: str | None) -> bool:
        if self.pending_state is None or not state or not cookie:
            return False
        expected, expires = self.pending_state
        if expires <= monotonic():
            self.pending_state = None
            return False
        if not (compare_digest(expected.encode(), state.encode()) and compare_digest(expected.encode(), cookie.encode())):
            return False
        self.pending_state = None
        return True

    async def exchange_code(self, code: str) -> tuple[AniListTokenResponse, AniListAccount]:
        try:
            token_response = await self.http.post(config.TOKEN_URL, json={
                "grant_type": "authorization_code", "client_id": self.settings.client_id,
                "client_secret": self.settings.client_secret, "redirect_uri": config.CALLBACK_URL, "code": code,
            })
            token_response.raise_for_status()
            token = AniListTokenResponse.model_validate(token_response.json())
            profile_response = await self.http.post(
                config.ANILIST_URL, json={"query": VIEWER_QUERY},
                headers={"Authorization": f"Bearer {token.access_token}"},
            )
            profile_response.raise_for_status()
            profile = profile_response.json()
            if profile.get("errors"):
                raise AniListAuthorizationError
            return token, AniListAccount.model_validate(profile["data"]["Viewer"])
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            raise AniListAuthorizationError from None
