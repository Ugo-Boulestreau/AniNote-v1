"""Contrats locaux de synchronisation des liens capturés."""

from uuid import UUID

from pydantic import AwareDatetime, HttpUrl, PositiveInt

from aninote.models.base import DomainModel, Label, SQLitePositiveInt
from aninote.models.dossier.documentation import Source


class CaptureInboxItem(DomainModel):
    id: UUID
    url: HttpUrl
    label: Label
    created_at: AwareDatetime


class CaptureInboxSyncResult(DomainModel):
    captures: list[CaptureInboxItem]
    acknowledged_imports: int


class CaptureInboxImportRequest(DomainModel):
    capture_id: UUID
    franchise_id: SQLitePositiveInt
    anime_entry_id: SQLitePositiveInt | None = None
    title: Label | None = None


class CaptureInboxImportResult(DomainModel):
    capture_id: UUID
    franchise_id: PositiveInt
    source: Source | None
    already_imported: bool
    acknowledgement_pending: bool
