"""Assemblage, résumés et validations des données d'un dossier."""

from typing import Self

from pydantic import Field, HttpUrl, PositiveInt, model_validator

from aninote.models.anime.anime import AnimeEntryBase, Franchise, FranchiseBase, IncludedAnimeEntry
from aninote.models.base import DomainModel, Label, SQLitePositiveInt
from aninote.models.dossier.documentation import DocumentationStatus, Source
from aninote.models.note import Note, NoteCategory, NoteStaffLink
from aninote.models.staff.staff import Credit, Staff, StaffMembership


class DossierCreate(FranchiseBase):
    anime_entries: list[AnimeEntryBase] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_anime_entries(self) -> Self:
        anime_ids = [entry.anilist_id for entry in self.anime_entries]
        if len(anime_ids) != len(set(anime_ids)):
            raise ValueError("Les entrées AniList du dossier doivent être uniques.")
        return self


class DossierRenameRequest(DomainModel):
    name: Label


class DossierCoverRequest(DomainModel):
    cover_image: HttpUrl | None


class DossierAnimeOrder(DomainModel):
    anime_entry_ids: list[SQLitePositiveInt] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_unique_entries(self) -> Self:
        if len(self.anime_entry_ids) != len(set(self.anime_entry_ids)):
            raise ValueError("Chaque œuvre doit apparaître une seule fois dans l'ordre proposé.")
        return self


class AnimeBroadcastSummary(DomainModel):
    """Informations de diffusion déjà enregistrées, utiles à la galerie."""

    status: str | None
    season: str | None
    year: PositiveInt | None


class DossierSummary(DomainModel):
    """Résumé d'un dossier pour la bibliothèque."""

    franchise: Franchise
    anime_entry_count: PositiveInt
    anime_anilist_ids: list[SQLitePositiveInt]
    broadcasts: list[AnimeBroadcastSummary]
    documentation_statuses: list[DocumentationStatus]


class Dossier(DomainModel):
    """Fiche complète d'une franchise et de ses données associées."""

    franchise: Franchise
    anime_entries: list[IncludedAnimeEntry] = Field(min_length=1)
    staff: list[Staff] = Field(default_factory=list)
    staff_memberships: list[StaffMembership] = Field(default_factory=list)
    credits: list[Credit] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    notes: list[Note] = Field(default_factory=list)
    note_staff_links: list[NoteStaffLink] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_relationships(self) -> Self:
        anime_entry_ids = [included.anime_entry.id for included in self.anime_entries]
        anilist_ids = [included.anime_entry.anilist_id for included in self.anime_entries]
        positions = [included.position for included in self.anime_entries]
        for values in (anime_entry_ids, anilist_ids, positions):
            if len(values) != len(set(values)):
                raise ValueError("Les œuvres et leurs positions doivent être uniques.")

        for items in (self.staff, self.credits, self.sources, self.notes):
            ids = [item.id for item in items]
            if len(ids) != len(set(ids)):
                raise ValueError("Un même objet ne doit apparaître qu'une fois.")

        staff_ids = {member.id for member in self.staff}
        source_ids = {source.id for source in self.sources}
        memberships: set[tuple[int, int]] = set()
        for membership in self.staff_memberships:
            if membership.anime_entry_id not in anime_entry_ids or membership.staff_id not in staff_ids:
                raise ValueError("Un rattachement de staff doit viser une œuvre et une personne du dossier.")
            key = (membership.anime_entry_id, membership.staff_id)
            if key in memberships:
                raise ValueError("Une personne ne peut être rattachée qu'une fois à une même œuvre du dossier.")
            memberships.add(key)
        for credit in self.credits:
            if credit.anime_entry_id not in anime_entry_ids or credit.staff_id not in staff_ids:
                raise ValueError("Un crédit doit viser une œuvre et une personne du dossier.")

        staff_note_keys: set[tuple[int, int]] = set()
        for item in (*self.sources, *self.notes):
            if item.franchise_id != self.franchise.id:
                raise ValueError("Une note ou une source doit appartenir au dossier.")
            if item.anime_entry_id is not None and item.anime_entry_id not in anime_entry_ids:
                raise ValueError("L'œuvre visée doit être incluse dans le dossier.")
            if item.staff_id is not None and item.staff_id not in staff_ids:
                raise ValueError("La personne visée doit être présente dans le dossier.")

        for note in self.notes:
            if note.source_id is not None and note.source_id not in source_ids:
                raise ValueError("Le lien d'une note doit appartenir au même dossier.")
            if note.category == NoteCategory.STAFF:
                # Le modèle Note a déjà vérifié que ces deux identifiants existent.
                assert note.anime_entry_id is not None and note.staff_id is not None
                key = (note.anime_entry_id, note.staff_id)
                if key in staff_note_keys:
                    raise ValueError("Une seule note de staff par personne et par œuvre.")
                staff_note_keys.add(key)

        notes_by_id = {note.id: note for note in self.notes}
        linked_pairs: set[tuple[int, int]] = set()
        for link in self.note_staff_links:
            note = notes_by_id.get(link.note_id)
            if note is None or note.source_id is None or note.category == NoteCategory.STAFF:
                raise ValueError("Une association Staff doit viser une note documentaire du dossier.")
            if link.staff_id not in staff_ids:
                raise ValueError("La personne associée doit être présente dans le dossier.")
            pair = (link.note_id, link.staff_id)
            if pair in linked_pairs:
                raise ValueError("Une note ne peut être associée qu'une fois à une même personne.")
            linked_pairs.add(pair)
        return self
