"""Modification et lecture des couvertures de dossiers."""

from fastapi import APIRouter, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from aninote.models.base import SQLitePositiveInt
from aninote.models.dossier.dossier import Dossier, DossierCoverRequest
from aninote.storage import dossiers
from aninote.storage.cover_images import MAX_COVER_BYTES, local_cover_path, remove_cover_file, save_cover_file
from aninote.storage.database import DEFAULT_DATABASE_PATH


router = APIRouter(prefix="/dossiers/{franchise_id}/cover", tags=["dossiers"])


@router.put("", operation_id="set_dossier_cover")
def set_dossier_cover(franchise_id: SQLitePositiveInt, request: DossierCoverRequest) -> Dossier:
    dossier = dossiers.set_dossier_cover(franchise_id, str(request.cover_image) if request.cover_image else None)
    if dossier is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dossier introuvable.")
    return dossier


@router.post("/file", operation_id="upload_dossier_cover")
async def upload_dossier_cover(franchise_id: SQLitePositiveInt, file: UploadFile) -> Dossier:
    try:
        if dossiers.get_dossier(franchise_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Dossier introuvable.")
        content = await file.read(MAX_COVER_BYTES + 1)
    finally:
        await file.close()
    try:
        cover = save_cover_file(content, franchise_id, DEFAULT_DATABASE_PATH)
    except ValueError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    try:
        dossier = dossiers.set_dossier_cover(franchise_id, cover)
        if dossier is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Dossier introuvable.")
        return dossier
    except BaseException:
        remove_cover_file(cover, franchise_id, DEFAULT_DATABASE_PATH)
        raise


@router.get("/file/{filename}", operation_id="get_dossier_cover_file", response_class=FileResponse)
def get_dossier_cover_file(franchise_id: SQLitePositiveInt, filename: str) -> FileResponse:
    dossier = dossiers.get_dossier(franchise_id)
    cover = f"/dossiers/{franchise_id}/cover/file/{filename}"
    target = local_cover_path(cover, franchise_id, DEFAULT_DATABASE_PATH)
    if dossier is None or dossier.franchise.cover_image != cover or target is None or not target.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Couverture introuvable.")
    media_type = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}[target.suffix]
    return FileResponse(target, media_type=media_type, headers={"X-Content-Type-Options": "nosniff"})
