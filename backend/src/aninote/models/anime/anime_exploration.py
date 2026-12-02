"""Résultat d’une exploration de relations entre anime."""

from typing import Literal

from pydantic import BaseModel, NonNegativeInt, computed_field

from aninote.models.anilist import AniListInt, AnimeSummary


ExplorationReason = Literal["entry_limit", "request_limit", "unavailable_relations"]


class ExploredAnime(AnimeSummary):
    depth: NonNegativeInt


class ExplorationLink(BaseModel):
    source_id: AniListInt
    target_id: AniListInt
    relation_type: str | None


class AnimeExploration(BaseModel):
    root_id: AniListInt
    entries: list[ExploredAnime]
    links: list[ExplorationLink]
    http_attempts: NonNegativeInt
    excluded_relation_types: list[str]
    unexplored_ids: list[AniListInt]
    partial_reasons: list[ExplorationReason]

    @computed_field
    @property
    def partial(self) -> bool:
        return bool(self.partial_reasons)
