"""Ajout, modification et suppression des liens documentaires."""

from fastapi import APIRouter, Response, status
from fastapi.exceptions import RequestValidationError

from aninote.api_responses import ErrorResponse
from aninote.models.base import SQLitePositiveInt
from aninote.models.dossier.documentation import Source, SourceBase, SourceCreateRequest, SourceReadStatus
from aninote.storage import sources


router = APIRouter(prefix="/dossiers/{franchise_id}/sources", tags=["sources"])


@router.post(
    "",
    summary="Ajouter une source au dossier ou à l'œuvre courante",
    operation_id="create_source",
    status_code=status.HTTP_201_CREATED,
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Dossier introuvable"}},
)
def create_source(franchise_id: SQLitePositiveInt, source: SourceCreateRequest) -> Source:
    try:
        return sources.create_source(franchise_id, source)
    except sources.SourceContextError as error:
        raise RequestValidationError([
            {"type": "value_error", "loc": ("body", "anime_entry_id"), "msg": str(error)},
        ]) from error


@router.put(
    "/{source_id}",
    summary="Remplacer les métadonnées d'une source en conservant son contexte",
    operation_id="update_source",
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Dossier ou source introuvable"}},
)
def update_source(franchise_id: SQLitePositiveInt, source_id: SQLitePositiveInt, source: SourceBase) -> Source:
    return sources.update_source(franchise_id, source_id, source)


@router.put(
    "/{source_id}/read-status",
    operation_id="set_source_read_status",
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
)
def set_source_read_status(
    franchise_id: SQLitePositiveInt, source_id: SQLitePositiveInt, body: SourceReadStatus,
) -> Source:
    return sources.set_source_read_status(franchise_id, source_id, body.is_read)


@router.delete(
    "/{source_id}",
    summary="Supprimer une source sans notes associées",
    operation_id="delete_source",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Dossier ou source introuvable"},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse, "description": "Source encore utilisée par des notes"},
    },
)
def delete_source(franchise_id: SQLitePositiveInt, source_id: SQLitePositiveInt) -> Response:
    sources.delete_source(franchise_id, source_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
