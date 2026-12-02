"""Données publiques du compte et données privées de la session OAuth."""

from pydantic import BaseModel, Field, NonNegativeInt, PositiveInt

from aninote.models.anilist import AnimeListItem, AnimePageInfo
from aninote.models.base import DomainModel, Label


class AniListAccount(DomainModel):
    id: PositiveInt
    name: Label


class AniListAccountStatus(DomainModel):
    login_url: str | None
    account: AniListAccount | None


class AniListTokenResponse(BaseModel):
    access_token: str = Field(min_length=1, repr=False)
    expires_in: int = Field(gt=0, le=366 * 24 * 60 * 60)


class StoredAniListSession(DomainModel):
    cookie_hash: str = Field(pattern="^[a-f0-9]{64}$")
    access_token: str = Field(min_length=1, repr=False)
    expires_at: float
    account: AniListAccount


class WatchingAnime(AnimeListItem):
    episodes: NonNegativeInt | None


class WatchingListEntry(BaseModel):
    anime: WatchingAnime | None
    progress: NonNegativeInt | None


class WatchingEntry(WatchingListEntry):
    anime: WatchingAnime


class WatchingPage(BaseModel):
    page_info: AnimePageInfo
    entries: list[WatchingListEntry | None]
