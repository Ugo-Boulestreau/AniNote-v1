"""Identités globales, rattachements locaux et crédits partagés."""

from fastapi import APIRouter, Query, Response, status

from aninote.api_responses import ErrorResponse
from aninote.models.base import SQLitePositiveInt
from aninote.models.dossier.dossier import Dossier
from aninote.models.dossier.documentation import Source, SourceBase
from aninote.models.staff.staff import Credit, CreditBase, Staff, StaffAttachRequest, StaffCreate, StaffRenameRequest
from aninote.models.staff.staff_detail import StaffDetail, StaffGalleryEntry
from aninote.models.note import NoteBase, StaffNote
from aninote.storage import sources, staff, staff_notes


router = APIRouter(tags=["staff"], responses={
    status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
    status.HTTP_409_CONFLICT: {"model": ErrorResponse},
})
context = "/dossiers/{franchise_id}/anime/{anime_id}/staff/{staff_id}"


@router.get("/staff", operation_id="list_staff")
def list_staff(q: str = Query(default="", max_length=200)) -> list[Staff]:
    return staff.list_staff(q)


@router.post("/staff", status_code=status.HTTP_201_CREATED, operation_id="create_staff")
def create_staff(body: StaffCreate) -> Staff:
    return staff.create_staff(body)


@router.get("/staff/gallery", operation_id="list_staff_gallery", summary="Galerie locale illustrée du staff")
def list_staff_gallery() -> list[StaffGalleryEntry]:
    return staff.list_staff_gallery()


@router.get("/staff/{staff_id}", operation_id="get_staff_detail", summary="Consulter la fiche locale d’une personne")
def get_staff_detail(staff_id: SQLitePositiveInt) -> StaffDetail:
    return staff.get_staff_detail(staff_id)


@router.post("/staff/{staff_id}/sources", status_code=status.HTTP_201_CREATED, operation_id="create_staff_source")
def create_staff_source(staff_id: SQLitePositiveInt, body: SourceBase) -> Source:
    return sources.create_staff_source(staff_id, body)


@router.post("/staff/{staff_id}/notes", operation_id="create_staff_note", status_code=status.HTTP_201_CREATED)
def create_staff_note(staff_id: SQLitePositiveInt, body: NoteBase) -> StaffNote:
    return staff_notes.save_staff_note(staff_id, body)


@router.put("/staff/{staff_id}/notes/{note_id}", operation_id="update_staff_note")
def update_staff_note(staff_id: SQLitePositiveInt, note_id: SQLitePositiveInt, body: NoteBase) -> StaffNote:
    return staff_notes.save_staff_note(staff_id, body, note_id)


@router.delete("/staff/{staff_id}/notes/{note_id}", operation_id="delete_staff_note", status_code=status.HTTP_204_NO_CONTENT)
def delete_staff_note(staff_id: SQLitePositiveInt, note_id: SQLitePositiveInt) -> Response:
    staff_notes.delete_staff_note(staff_id, note_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/staff/{staff_id}", operation_id="rename_staff")
def rename_staff(staff_id: SQLitePositiveInt, body: StaffRenameRequest) -> Staff:
    return staff.rename_staff(staff_id, body.name)


@router.post("/dossiers/{franchise_id}/anime/{anime_id}/staff", status_code=status.HTTP_201_CREATED,
             operation_id="attach_staff")
def attach_staff(franchise_id: SQLitePositiveInt, anime_id: SQLitePositiveInt, body: StaffAttachRequest) -> Dossier:
    return staff.attach_staff(franchise_id, anime_id, body)


@router.delete(context, operation_id="detach_staff_from_anime")
def detach_staff_from_anime(franchise_id: SQLitePositiveInt, anime_id: SQLitePositiveInt, staff_id: SQLitePositiveInt) -> Dossier:
    return staff.detach_staff(franchise_id, staff_id, anime_id)


@router.delete("/dossiers/{franchise_id}/staff/{staff_id}", operation_id="detach_staff_from_dossier")
def detach_staff_from_dossier(franchise_id: SQLitePositiveInt, staff_id: SQLitePositiveInt) -> Dossier:
    return staff.detach_staff(franchise_id, staff_id)


@router.post(context + "/credits", status_code=status.HTTP_201_CREATED, operation_id="add_credit")
def add_credit(franchise_id: SQLitePositiveInt, anime_id: SQLitePositiveInt, staff_id: SQLitePositiveInt, body: CreditBase) -> Dossier:
    return staff.write_credit(franchise_id, anime_id, staff_id, body)


@router.put(context + "/credits/{credit_id}", operation_id="update_credit")
def update_credit(franchise_id: SQLitePositiveInt, anime_id: SQLitePositiveInt, staff_id: SQLitePositiveInt,
                  credit_id: SQLitePositiveInt, body: CreditBase) -> Credit:
    return staff.update_credit(franchise_id, anime_id, staff_id, credit_id, body)


@router.delete(context + "/credits/{credit_id}", operation_id="delete_credit")
def delete_credit(franchise_id: SQLitePositiveInt, anime_id: SQLitePositiveInt, staff_id: SQLitePositiveInt,
                  credit_id: SQLitePositiveInt) -> Dossier:
    return staff.write_credit(franchise_id, anime_id, staff_id, None, credit_id)
