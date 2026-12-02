"""Fiche de lecture d’une personne et références à ses contextes locaux."""

from pydantic import Field, HttpUrl, PositiveInt

from aninote.models.anime.anime import AnimeEntry, Franchise
from aninote.models.base import DomainModel
from aninote.models.dossier.documentation import Source
from aninote.models.note import Note, NoteStaffLink, StaffNote
from aninote.models.staff.staff import Credit, Staff, StaffMembership


class StaffDossierMembership(StaffMembership):
    """Présence explicite dans une œuvre, avec son dossier d’origine."""

    franchise_id: PositiveInt


class StaffDossier(Franchise):
    """Dossier associé à une personne."""


class StaffGalleryEntry(Staff):
    cover_images: list[HttpUrl] = Field(default_factory=list, max_length=3)


class StaffDetail(DomainModel):
    staff: Staff
    general_notes: list[StaffNote] = Field(default_factory=list)
    credits: list[Credit] = Field(default_factory=list)
    anime_entries: list[AnimeEntry] = Field(default_factory=list)
    dossiers: list[StaffDossier] = Field(default_factory=list)
    staff_memberships: list[StaffDossierMembership] = Field(default_factory=list)
    notes: list[Note] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    note_staff_links: list[NoteStaffLink] = Field(default_factory=list)
