"""Contrat des métadonnées publiques reçues d'AniList."""

from typing import Annotated, Literal

from pydantic import (
    AliasChoices, AliasPath, BaseModel, Field, HttpUrl, NonNegativeInt, PositiveInt, StringConstraints, field_validator,
)


AniListInt = Annotated[int, Field(gt=0, le=2**31 - 1)]
AnimeSearchTerm = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
SEARCH_PAGE_SIZE = 10


class AnimeTitle(BaseModel):
    romaji: str | None
    english: str | None
    native: str | None


class AnimeSummary(BaseModel):
    anilist_id: AniListInt
    title: AnimeTitle | None
    format: str | None
    year: PositiveInt | None
    cover_image: HttpUrl | None = Field(
        default=None, validation_alias=AliasChoices("cover_image", AliasPath("coverImage", "large")),
    )


class AnimeListItem(AnimeSummary):
    status: str | None = None


class AnimeDetail(AnimeSummary):
    season: str | None
    status: str | None
    episodes: NonNegativeInt | None
    average_score: Annotated[int, Field(ge=0, le=100)] | None = None
    genres: list[str] = Field(default_factory=list)
    studios: list[str] = Field(
        default_factory=list, validation_alias=AliasChoices(AliasPath("studios", "nodes"), "studios"),
    )

    @field_validator("genres", mode="before")
    @classmethod
    def empty_genres_if_unknown(cls, value):
        return [] if value is None else value

    @field_validator("studios", mode="before")
    @classmethod
    def read_studio_names(cls, value):
        # GraphQL renvoie des objets ; le cache conserve déjà les noms normalisés.
        if value is None:
            return []
        if isinstance(value, list):
            return [studio.get("name") if isinstance(studio, dict) else studio
                    for studio in value if studio is not None]
        return value


class RelatedMedia(AnimeSummary):
    media_type: Literal["ANIME", "MANGA"]


class AnimeRelation(BaseModel):
    relation_type: str | None
    entry: RelatedMedia


class AnimeRelations(AnimeSummary):
    relations: list[AnimeRelation] = Field(
        validation_alias=AliasChoices(AliasPath("relations", "edges"), "relations"),
    )

    @field_validator("relations")
    @classmethod
    def keep_anime_relations(cls, relations: list[AnimeRelation]) -> list[AnimeRelation]:
        return [relation for relation in relations if relation.entry.media_type == "ANIME"]


class AnimeRelationsPage(BaseModel):
    entries: list[AnimeRelations]


class AnimePageInfo(BaseModel):
    current_page: AniListInt
    has_next_page: bool


class AnimeSearchPage(BaseModel):
    page_info: AnimePageInfo
    entries: Annotated[list[AnimeListItem], Field(max_length=SEARCH_PAGE_SIZE)]
