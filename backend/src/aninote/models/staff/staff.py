"""Identité du staff et participation aux œuvres."""

from enum import StrEnum
from typing import Annotated, Self

from pydantic import Field, PositiveInt, field_validator, model_validator

from aninote.models.base import DomainModel, Label, SQLitePositiveInt, TimestampedModel


class StaffBase(DomainModel):
    name: Label
    anilist_id: SQLitePositiveInt | None = None


class Staff(StaffBase):
    """L'identité locale reste indépendante des identifiants des fournisseurs."""

    id: PositiveInt


class StaffCreate(DomainModel):
    name: Label


class StaffMembership(DomainModel):
    """Présence d'une personne dans une œuvre du dossier courant."""

    anime_entry_id: SQLitePositiveInt
    staff_id: SQLitePositiveInt


class StaffAttachRequest(DomainModel):
    staff_id: SQLitePositiveInt | None = None
    name: Label | None = None

    @model_validator(mode="after")
    def choose_person(self) -> Self:
        if (self.staff_id is None) == (self.name is None):
            raise ValueError("Choisir une personne existante ou saisir un nouveau nom.")
        return self


class StaffRenameRequest(DomainModel):
    name: Label


class CreditScope(StrEnum):
    ANIME = "anime"
    EPISODES = "episodes"
    SEQUENCE = "sequence"


EpisodeNumber = Annotated[int, Field(strict=True, ge=0, le=2**53 - 1)]


class CreditBase(DomainModel):
    provider: Label | None = None
    external_reference: Label | None = None
    role: Label | None = None
    scope: CreditScope = CreditScope.ANIME
    episode_numbers: list[EpisodeNumber] = Field(default_factory=list)
    sequence_label: Label | None = None

    @field_validator("episode_numbers")
    @classmethod
    def normalize_episodes(cls, values: list[int]) -> list[int]:
        return sorted(set(values))

    @model_validator(mode="after")
    def validate_credit(self) -> Self:
        if self.external_reference is not None and self.provider is None:
            raise ValueError("Une référence externe doit indiquer son fournisseur.")
        if self.scope == CreditScope.EPISODES:
            if not self.episode_numbers or self.sequence_label is not None:
                raise ValueError("Un crédit par épisodes exige une liste d'épisodes et aucune séquence.")
        elif self.scope == CreditScope.SEQUENCE:
            if self.sequence_label is None or self.episode_numbers:
                raise ValueError("Un crédit de séquence exige un libellé et aucun épisode.")
        elif self.episode_numbers or self.sequence_label is not None:
            raise ValueError("Un crédit sur l'œuvre entière n'a ni épisodes ni séquence.")
        return self


class Credit(CreditBase, TimestampedModel):
    """Participation à une œuvre, avec un rôle modifiable."""

    id: PositiveInt
    anime_entry_id: PositiveInt
    staff_id: PositiveInt
