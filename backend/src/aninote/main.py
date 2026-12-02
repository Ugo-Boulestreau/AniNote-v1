"""Assemblage, cycle de vie et configuration de l'application FastAPI."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import httpx

from aninote.clients.anilist.cache import AniListCache
from aninote.clients.anilist.account import AniListAccountClient, AniListOAuthSettings
from aninote.clients.anilist.client import AniListClient
from aninote.clients.capture_inbox import CaptureInboxClient
from aninote.error_handlers import register_exception_handlers
from aninote.route.anime import router as anime_router
from aninote.route.anilist_account import HideOAuthCallback, router as anilist_account_router
from aninote.route.capture_inbox import router as capture_inbox_router
from aninote.route.dossiers import router as dossiers_router
from aninote.route.notes import router as notes_router
from aninote.route.sources import router as sources_router
from aninote.route.system import router as system_router
from aninote.route.staff import router as staff_router
from aninote.route.covers import router as covers_router
from aninote.route.previews import router as previews_router
from aninote.clients.public_http import PublicHTTPTransport
from aninote.services.source_preview import SourcePreviewService
from aninote.storage.anilist_session import AniListSessionStore


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    inbox_url = os.environ.get("ANINOTE_CAPTURE_INBOX_URL")
    inbox_token = os.environ.get("ANINOTE_CAPTURE_INBOX_TOKEN")
    if bool(inbox_url) != bool(inbox_token):
        raise RuntimeError("Configurez ensemble ANINOTE_CAPTURE_INBOX_URL et ANINOTE_CAPTURE_INBOX_TOKEN.")

    async with httpx.AsyncClient(
        timeout=5.0, headers={"Accept": "application/json", "User-Agent": "AniNote/0.1.0"},
    ) as http, httpx.AsyncClient(
        timeout=8, transport=PublicHTTPTransport(), trust_env=False,
        headers={"User-Agent": "AniNote/0.1.0 (link preview)", "Accept": "text/html,application/json"},
    ) as previews_http, httpx.AsyncClient(
        timeout=10.0, trust_env=False,
        headers={"Accept": "application/json", "User-Agent": "AniNote/0.1.0 (capture inbox)"},
    ) as inbox_http:
        app.state.anilist = AniListClient(http, AniListCache())
        account_settings = AniListOAuthSettings.from_environment()
        app.state.anilist_account = AniListAccountClient(http, account_settings) if account_settings else None
        app.state.anilist_session = AniListSessionStore()
        app.state.previews = SourcePreviewService(previews_http)
        app.state.capture_inbox = (
            CaptureInboxClient(inbox_http, inbox_url, inbox_token)
            if inbox_url and inbox_token else None
        )
        access_log = logging.getLogger("uvicorn.access")
        private_callback = HideOAuthCallback()
        access_log.addFilter(private_callback)
        try:
            yield
        finally:
            access_log.removeFilter(private_callback)


app = FastAPI(
    title="AniNote API",
    version="0.1.0",
    description="API locale pour les dossiers, notes et liens personnels AniNote.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_credentials=False,
    expose_headers=["Retry-After"],
)


register_exception_handlers(app)

app.include_router(staff_router)
app.include_router(capture_inbox_router)
app.include_router(covers_router)
app.include_router(previews_router)
app.include_router(system_router)
app.include_router(dossiers_router)
app.include_router(sources_router)
app.include_router(notes_router)
app.include_router(anime_router)
app.include_router(anilist_account_router)
