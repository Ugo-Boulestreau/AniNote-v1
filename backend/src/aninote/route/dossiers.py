"""Création et lecture des dossiers."""

from hashlib import sha256

from fastapi import APIRouter, HTTPException, Request, Response, status
from starlette.concurrency import run_in_threadpool

from aninote.api_responses import ErrorResponse
from aninote.api_responses.anilist_api_responses import ANILIST_ERROR_RESPONSES
from aninote.models.anime.anime import AnimeEntry, AnimeEntryBase, IncludedAnimeEntry
from aninote.models.dossier.documentation import AnimeDocumentationStatusRequest
from aninote.models.base import SQLitePositiveInt
from aninote.models.dossier.dossier import Dossier, DossierAnimeOrder, DossierCreate, DossierRenameRequest, DossierSummary
from aninote.storage import dossiers


router = APIRouter(prefix="/dossiers", tags=["dossiers"])


@router.put(
    "/{franchise_id}/anime/{anime_id}/documentation-status",
    summary="Modifier l’état de documentation d’une œuvre dans ce dossier",
    operation_id="set_anime_documentation_status",
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
)
def set_anime_documentation_status(franchise_id: SQLitePositiveInt, anime_id: SQLitePositiveInt, request: AnimeDocumentationStatusRequest) -> IncludedAnimeEntry:
    entry = dossiers.set_anime_documentation_status(franchise_id, anime_id, request)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Œuvre absente de ce dossier.")
    return entry


@router.delete(
    "/{franchise_id}/anime/{anime_id}",
    summary="Retirer une œuvre du dossier",
    operation_id="remove_dossier_anime",
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse, "description": "Dernière œuvre du dossier"},
    },
)
def remove_dossier_anime(franchise_id: SQLitePositiveInt, anime_id: SQLitePositiveInt) -> Dossier:
    dossier = dossiers.remove_anime_entry(franchise_id, anime_id)
    if dossier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Œuvre absente de ce dossier.")
    return dossier


@router.post(
    "/{franchise_id}/anime",
    summary="Ajouter une œuvre au dossier",
    operation_id="add_dossier_anime",
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
)
def add_dossier_anime(franchise_id: SQLitePositiveInt, entry: AnimeEntryBase) -> Dossier:
    dossier = dossiers.add_anime_entry(franchise_id, entry)
    if dossier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dossier introuvable.")
    return dossier


@router.post(
    "/{franchise_id}/anime/{anime_id}/details",
    summary="Initialiser une seule fois la fiche locale d’une œuvre",
    operation_id="initialize_anime_details",
    responses={**ANILIST_ERROR_RESPONSES, status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
)
async def initialize_anime_details(franchise_id: SQLitePositiveInt, anime_id: SQLitePositiveInt, request: Request) -> AnimeEntry:
    return await _load_anime_details(franchise_id, anime_id, request, refresh=False)


@router.post(
    "/{franchise_id}/anime/{anime_id}/details/refresh",
    summary="Actualiser la fiche locale d’une œuvre depuis AniList",
    operation_id="refresh_anime_details",
    responses={**ANILIST_ERROR_RESPONSES, status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
)
async def refresh_anime_details(franchise_id: SQLitePositiveInt, anime_id: SQLitePositiveInt, request: Request) -> AnimeEntry:
    return await _load_anime_details(franchise_id, anime_id, request, refresh=True)


async def _load_anime_details(franchise_id: int, anime_id: int, request: Request, *, refresh: bool) -> AnimeEntry:
    entry = await run_in_threadpool(dossiers.get_anime_entry, franchise_id, anime_id)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Œuvre absente de ce dossier.")
    if entry.details is not None and not refresh:
        return entry
    details = await request.app.state.anilist.detail(entry.anilist_id, refresh=True)
    saved = await run_in_threadpool(dossiers.save_anime_details, franchise_id, anime_id, details, refresh=refresh)
    if saved is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Œuvre absente de ce dossier.")
    return saved


@router.put(
    "/{franchise_id}/name",
    summary="Renommer un dossier",
    operation_id="rename_dossier",
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Dossier introuvable"},
    },
)
def rename_dossier(franchise_id: SQLitePositiveInt, request: DossierRenameRequest) -> Dossier:
    dossier = dossiers.rename_dossier(franchise_id, request)
    if dossier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dossier introuvable.")
    return dossier


@router.delete(
    "/{franchise_id}",
    summary="Supprimer un dossier et ses données propres",
    operation_id="delete_dossier",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Dossier introuvable"},
    },
)
def delete_dossier(franchise_id: SQLitePositiveInt) -> Response:
    if not dossiers.delete_dossier(franchise_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dossier introuvable.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/{franchise_id}/anime-order",
    summary="Modifier l'ordre des œuvres du dossier",
    operation_id="reorder_dossier_anime",
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Dossier introuvable"},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"description": "Ordre invalide"},
    },
)
def reorder_dossier_anime(franchise_id: SQLitePositiveInt, order: DossierAnimeOrder) -> Dossier:
    dossier = dossiers.reorder_anime_entries(franchise_id, order)
    if dossier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dossier introuvable.")
    return dossier


@router.post(
    "",
    summary="Créer un dossier",
    operation_id="create_dossier",
    status_code=status.HTTP_201_CREATED,
    responses={status.HTTP_409_CONFLICT: {"model": ErrorResponse, "description": "Œuvre déjà présente dans un dossier"}},
)
def create_dossier(draft: DossierCreate, reject_existing: bool = False) -> Dossier:
    if not reject_existing:
        return dossiers.create_dossier(draft)
    if len(draft.anime_entries) != 1:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "La vérification exige une seule œuvre.")
    try:
        return dossiers.create_dossier(draft, reject_existing=True)
    except dossiers.DossierAnimeAlreadyIncluded as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from None


@router.get(
    "",
    summary="Lister les dossiers",
    operation_id="list_dossiers",
)
def list_dossiers() -> list[DossierSummary]:
    return dossiers.list_dossiers()


@router.get(
    "/{franchise_id}",
    summary="Relire un dossier",
    operation_id="get_dossier",
    response_model=Dossier,
    responses={
        status.HTTP_304_NOT_MODIFIED: {"description": "Le dossier en cache est à jour."},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Dossier introuvable"},
    },
)
def get_dossier(franchise_id: SQLitePositiveInt, request: Request) -> Response:
    dossier = dossiers.get_dossier(franchise_id)
    if dossier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dossier introuvable.")
    body = dossier.model_dump_json(by_alias=True).encode("utf-8")
    etag = f'"{sha256(body).hexdigest()}"'
    headers = {"Cache-Control": "private, no-cache", "ETag": etag}
    validators = {
        tag.strip().removeprefix("W/")
        for field in request.headers.getlist("if-none-match")
        for tag in field.split(",")
    }
    if validators.intersection({etag, "*"}):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    return Response(body, media_type="application/json", headers=headers)
