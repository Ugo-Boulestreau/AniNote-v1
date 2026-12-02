"""Vérifie le parcours OAuth sans compte réel et la persistance DPAPI sur Windows."""

from pathlib import Path
import os
from tempfile import TemporaryDirectory
from time import time
import unittest
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
import httpx

from aninote.clients.anilist import config
from aninote.clients.anilist.errors import AniListSessionExpiredError
from aninote.main import app
from aninote.models.anilist_account import StoredAniListSession
from aninote.route.anilist_account import SESSION_COOKIE, STATE_COOKIE
from aninote.storage.anilist_session import AniListSessionStore, hash_session_cookie


ACCOUNT_API = config.ACCOUNT_API_PATH
PROFILE = {"id": 123, "name": "Compte de test"}


class AniListAccountDisabledTests(unittest.TestCase):
    def test_optional_settings(self):
        with patch.dict(os.environ, {"ANINOTE_ANILIST_CLIENT_ID": "", "ANINOTE_ANILIST_CLIENT_SECRET": ""}):
            with TestClient(app, follow_redirects=False) as client:
                self.assertEqual(client.get(f"{ACCOUNT_API}/session").json(), {"login_url": None, "account": None})
                self.assertTrue(client.get(f"{ACCOUNT_API}/login").headers["location"].endswith("connexion=indisponible"))


@unittest.skipUnless(os.name == "nt", "Le stockage persistant utilise DPAPI Windows.")
class AniListAccountTests(unittest.TestCase):
    def setUp(self):
        temporary = self.enterContext(TemporaryDirectory())
        self.path = Path(temporary) / "session.dpapi"
        self.enterContext(patch.dict(os.environ, {
            "ANINOTE_ANILIST_CLIENT_ID": "789", "ANINOTE_ANILIST_CLIENT_SECRET": "secret-fictif",
        }))
        self.enterContext(patch("aninote.main.AniListSessionStore", side_effect=lambda: AniListSessionStore(self.path)))

    def start(self, client):
        response = client.get(f"{ACCOUNT_API}/login")
        self.assertEqual(response.status_code, 303)
        query = parse_qs(urlsplit(response.headers["location"]).query)
        self.assertEqual(query["redirect_uri"], [config.CALLBACK_URL])
        self.assertEqual(query["client_id"], ["789"])
        return query["state"][0]

    def test_persistent_cookie_identity_and_logout(self):
        with TestClient(app, base_url=config.FRONTEND_ORIGIN, follow_redirects=False) as client:
            state = self.start(client)
            post = AsyncMock(side_effect=[
                httpx.Response(200, json={"access_token": "jeton-fictif", "expires_in": 86400},
                               request=httpx.Request("POST", config.TOKEN_URL)),
                httpx.Response(200, json={"data": {"Viewer": PROFILE}},
                               request=httpx.Request("POST", config.ANILIST_URL)),
            ])
            with patch.object(app.state.anilist_account.http, "post", post):
                wrong = client.get(f"{ACCOUNT_API}/callback", params={"state": "inconnu", "code": "code-fictif"})
                self.assertTrue(wrong.headers["location"].endswith("connexion=invalide"))
                post.assert_not_called()
                response = client.get(f"{ACCOUNT_API}/callback", params={"state": state, "code": "code-fictif"})
                self.assertTrue(response.headers["location"].endswith("connexion=ok"))
                session_cookie = response.cookies[SESSION_COOKIE]
                session_header = next(value for value in response.headers.get_list("set-cookie") if value.startswith(SESSION_COOKIE))
                self.assertIn("HttpOnly", session_header)
                self.assertIn("Max-Age=86400", session_header)
                self.assertNotIn("jeton-fictif", session_header)
                self.assertNotIn(b"jeton-fictif", self.path.read_bytes())
                self.assertEqual(post.await_args_list[1].kwargs["headers"], {"Authorization": "Bearer jeton-fictif"})
                client.cookies.set(STATE_COOKIE, state, path=f"{ACCOUNT_API}/callback")
                replay = client.get(f"{ACCOUNT_API}/callback", params={"state": state, "code": "code-fictif"})
                self.assertTrue(replay.headers["location"].endswith("connexion=invalide"))
                self.assertEqual(post.await_count, 2)

        with TestClient(app, base_url=config.FRONTEND_ORIGIN) as restarted:
            self.assertIsNone(restarted.get(f"{ACCOUNT_API}/session").json()["account"])
            restarted.cookies.set(SESSION_COOKIE, session_cookie, path=ACCOUNT_API)
            response = restarted.get(f"{ACCOUNT_API}/session")
            self.assertEqual(response.json()["account"], PROFILE)
            self.assertEqual(response.headers["cache-control"], "no-store")
            with patch("aninote.storage.anilist_session.time", return_value=float("inf")):
                self.assertIsNone(restarted.get(f"{ACCOUNT_API}/session").json()["account"])
            denied = restarted.post(f"{ACCOUNT_API}/logout", headers={"Origin": "https://example.com"})
            self.assertEqual(denied.status_code, 403)
            self.assertTrue(self.path.exists())
            disconnected = restarted.post(f"{ACCOUNT_API}/logout", headers={"Origin": config.FRONTEND_ORIGIN})
            self.assertEqual(disconnected.status_code, 204)
            self.assertFalse(self.path.exists())

    def test_cancelled_authorization_never_creates_a_session(self):
        with TestClient(app, base_url=config.FRONTEND_ORIGIN, follow_redirects=False) as client:
            state = self.start(client)
            response = client.get(f"{ACCOUNT_API}/callback", params={"state": state, "error": "access_denied"})
            self.assertTrue(response.headers["location"].endswith("connexion=annulee"))
            self.assertFalse(self.path.exists())

    def test_watching_requires_session_and_clears_it_if_provider_refuses_token(self):
        with TestClient(app, base_url=config.FRONTEND_ORIGIN) as client:
            with patch.object(app.state.anilist, "list_watching", new_callable=AsyncMock) as fetch:
                self.assertEqual(client.get(f"{ACCOUNT_API}/watching").status_code, 401)
                fetch.assert_not_called()
                cookie = "identifiant-fictif"
                app.state.anilist_session.save(StoredAniListSession(
                    cookie_hash=hash_session_cookie(cookie), access_token="jeton-fictif",
                    expires_at=time() + 3600, account=PROFILE,
                ))
                client.cookies.set(SESSION_COOKIE, cookie, path=ACCOUNT_API)
                fetch.return_value = []
                result = client.get(f"{ACCOUNT_API}/watching")
                self.assertEqual(result.json(), [])
                self.assertEqual(result.headers["cache-control"], "no-store")
                fetch.assert_awaited_once_with(123, "jeton-fictif")
                fetch.side_effect = AniListSessionExpiredError()
                self.assertEqual(client.get(f"{ACCOUNT_API}/watching").status_code, 401)
                self.assertFalse(self.path.exists())
