"""Franchises, entrées anime et ordre des œuvres dans un dossier."""

import json
import re

from pydantic import HttpUrl, NonNegativeInt, PositiveInt, field_validator

from aninote.models.anilist import AnimeDetail
from aninote.models.dossier.documentation import DocumentationStatus
from aninote.models.base import DomainModel, Label, SQLitePositiveInt, TimestampedModel


class FranchiseBase(DomainModel):
    name: Label
    root_anilist_id: SQLitePositiveInt | None = None
    default_cover_image: HttpUrl | None = None

    @field_validator("default_cover_image")
    @classmethod
    def validate_default_cover_image(cls, value):
        if value is not None and (
            value.scheme != "https"
            or re.fullmatch(r"s[1-4]\.anilist\.co", value.host) is None
            or not value.path.startswith("/file/anilistcdn/media/anime/cover/")
        ):
            raise ValueError("L’affiche par défaut doit être une image de couverture AniList.")
        return value


class Franchise(FranchiseBase, TimestampedModel):
    id: PositiveInt
    cover_image: str | None = None


class AnimeEntryBase(DomainModel):
    anilist_id: SQLitePositiveInt
    title: Label
    format: Label | None = None


class AnimeEntry(AnimeEntryBase):
    id: PositiveInt
    details: AnimeDetail | None = None

    @field_validator("details", mode="before")
    @classmethod
    def read_stored_details(cls, value):
        return json.loads(value) if isinstance(value, str) else value


class IncludedAnimeEntry(DomainModel):
    """Une œuvre et la position de son onglet dans le dossier."""

    anime_entry: AnimeEntry
    position: NonNegativeInt
    documentation_status: DocumentationStatus = DocumentationStatus.TODO
