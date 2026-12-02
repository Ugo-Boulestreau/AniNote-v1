"""Notes personnelles, catégories et références documentaires vers le staff."""

from enum import StrEnum
import json
from typing import Self

from pydantic import PositiveInt, field_validator, model_validator

from aninote.models.base import DomainModel, Label, SQLitePositiveInt, TimestampedModel
from aninote.models.staff.staff import Staff
from aninote.models.note_content import NoteContent


class NoteCategory(StrEnum):
    STAFF = "staff"
    ANIMATION = "animation"
    INTERVIEW = "interview"
    MISC = "misc"


class NoteBase(DomainModel):
    category: NoteCategory
    title: Label | None = None
    content: NoteContent

    def _validate_staff_context(self, anime_id: int | None, staff_ref: int | str | None) -> None:
        if self.category == NoteCategory.STAFF and (anime_id is None or staff_ref is None):
            raise ValueError("Une note de staff doit viser une œuvre et une personne.")


class Note(NoteBase, TimestampedModel):
    id: PositiveInt
    franchise_id: PositiveInt
    anime_entry_id: PositiveInt | None = None
    staff_id: PositiveInt | None = None
    source_id: PositiveInt | None = None

    @field_validator("content", mode="before")
    @classmethod
    def read_stored_content(cls, value):
        return json.loads(value) if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_staff_note(self) -> Self:
        self._validate_staff_context(self.anime_entry_id, self.staff_id)
        return self


class NoteCreateRequest(NoteBase):
    anime_entry_id: SQLitePositiveInt | None = None
    staff_id: SQLitePositiveInt | None = None
    source_id: SQLitePositiveInt | None = None


class StaffNote(NoteBase, TimestampedModel):
    """Note générale d'une personne, indépendante des dossiers et œuvres."""

    id: PositiveInt
    staff_id: PositiveInt


class NoteStaffLink(DomainModel):
    """Référence documentaire ; son contexte est celui de la note."""

    note_id: PositiveInt
    staff_id: PositiveInt


class NoteStaffLinkRequest(DomainModel):
    staff_id: SQLitePositiveInt | None = None
    staff_name: Label | None = None

    @model_validator(mode="after")
    def choose_person(self) -> Self:
        if (self.staff_id is None) == (self.staff_name is None):
            raise ValueError("Choisir une personne existante ou saisir le nom d'une nouvelle personne.")
        return self


class NoteStaffAssignment(DomainModel):
    staff: Staff
    link: NoteStaffLink
