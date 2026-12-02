"""Traduction des erreurs métier en réponses HTTP de l'API."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from aninote.clients.anilist.errors import AniListError
from aninote.storage import dossiers, notes, sources
from aninote.storage.staff import StaffOperationError


async def handle_anilist_error(_request: Request, error: AniListError) -> JSONResponse:
    headers = {"Retry-After": str(error.retry_after)} if error.retry_after is not None else None
    payload: dict[str, str | int] = {"detail": str(error)}
    if error.http_attempts is not None:
        payload["http_attempts"] = error.http_attempts
    return JSONResponse(payload, status_code=error.status_code, headers=headers)


async def handle_source_error(
    _request: Request, error: sources.SourceNotFoundError | sources.SourceInUseError,
) -> JSONResponse:
    code = status.HTTP_409_CONFLICT if isinstance(error, sources.SourceInUseError) else status.HTTP_404_NOT_FOUND
    return JSONResponse({"detail": str(error)}, status_code=code)


async def handle_note_not_found(_request: Request, error: notes.NoteNotFoundError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=status.HTTP_404_NOT_FOUND)


async def handle_note_link_conflict(_request: Request, error: notes.NoteLinkConflictError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=status.HTTP_409_CONFLICT)


async def handle_note_context_error(_request: Request, error: notes.NoteContextError) -> JSONResponse:
    return JSONResponse({"detail": [
        {"type": "value_error", "loc": ["body"], "msg": str(error)},
    ]}, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT)


async def handle_staff_error(_request: Request, error: StaffOperationError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=error.status_code)


async def handle_dossier_order_error(_request: Request, error: dossiers.DossierOrderError) -> JSONResponse:
    return JSONResponse({"detail": [
        {"type": "value_error", "loc": ["body", "anime_entry_ids"], "msg": str(error)},
    ]}, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT)


async def handle_last_anime_error(_request: Request, error: dossiers.DossierLastAnimeError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=status.HTTP_409_CONFLICT)


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(dossiers.DossierLastAnimeError, handle_last_anime_error)
    app.add_exception_handler(dossiers.DossierOrderError, handle_dossier_order_error)
    app.add_exception_handler(AniListError, handle_anilist_error)
    app.add_exception_handler(sources.SourceNotFoundError, handle_source_error)
    app.add_exception_handler(sources.SourceInUseError, handle_source_error)
    app.add_exception_handler(notes.NoteNotFoundError, handle_note_not_found)
    app.add_exception_handler(notes.NoteLinkConflictError, handle_note_link_conflict)
    app.add_exception_handler(notes.NoteContextError, handle_note_context_error)
    app.add_exception_handler(StaffOperationError, handle_staff_error)
