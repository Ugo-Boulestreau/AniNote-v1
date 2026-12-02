"""Écriture des notes et gestion de leurs associations au staff."""

from fastapi import APIRouter, Response, status

from aninote.api_responses import ErrorResponse
from aninote.models.base import SQLitePositiveInt
from aninote.models.note import Note, NoteBase, NoteCreateRequest, NoteStaffAssignment, NoteStaffLinkRequest
from aninote.storage import notes


router = APIRouter(prefix="/dossiers/{franchise_id}/notes", tags=["notes"])


@router.post(
    "", operation_id="create_note",
    summary="Créer une note dans le dossier ou dans le contexte de sa source",
    status_code=status.HTTP_201_CREATED,
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Dossier introuvable"}},
)
def create_note(franchise_id: SQLitePositiveInt, note: NoteCreateRequest) -> Note:
    return notes.create_note(franchise_id, note)


@router.put(
    "/{note_id}", operation_id="update_note",
    summary="Remplacer le contenu d'une note en conservant son contexte",
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Dossier ou note introuvable"}},
)
def update_note(franchise_id: SQLitePositiveInt, note_id: SQLitePositiveInt, note: NoteBase) -> Note:
    return notes.update_note(franchise_id, note_id, note)


@router.delete(
    "/{note_id}", operation_id="delete_note",
    summary="Supprimer une note et ses références vers le staff",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Dossier ou note introuvable"}},
)
def delete_note(franchise_id: SQLitePositiveInt, note_id: SQLitePositiveInt) -> Response:
    notes.delete_note(franchise_id, note_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{note_id}/staff-links",
    operation_id="add_note_staff_link", status_code=status.HTTP_201_CREATED,
    summary="Associer une note documentaire à une personne existante ou créée manuellement",
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Dossier ou note introuvable"},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse, "description": "Association déjà existante"},
    },
)
def add_note_staff_link(franchise_id: SQLitePositiveInt, note_id: SQLitePositiveInt,
                        request: NoteStaffLinkRequest) -> NoteStaffAssignment:
    return notes.add_staff_link(franchise_id, note_id, request)


@router.delete(
    "/{note_id}/staff-links/{staff_id}",
    operation_id="remove_note_staff_link", status_code=status.HTTP_204_NO_CONTENT,
    summary="Retirer une association sans supprimer la note ou la personne",
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Association introuvable"}},
)
def remove_note_staff_link(franchise_id: SQLitePositiveInt, note_id: SQLitePositiveInt,
                           staff_id: SQLitePositiveInt) -> Response:
    notes.remove_staff_link(franchise_id, note_id, staff_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
