"""Synchronisation manuelle des captures vers les sources d’AniNote."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from starlette.concurrency import run_in_threadpool

from aninote.api_responses import ErrorResponse
from aninote.clients.capture_inbox import (
    CaptureInboxClient,
    CaptureInboxUnavailableError,
)
from aninote.models.capture_inbox import (
    CaptureInboxImportRequest,
    CaptureInboxImportResult,
    CaptureInboxSyncResult,
)
from aninote.models.dossier.documentation import SourceCreateRequest
from aninote.storage import capture_inbox, sources
from aninote.storage.database import DEFAULT_DATABASE_PATH
from aninote.storage.sources import SourceContextError, SourceNotFoundError


router = APIRouter(prefix="/capture-inbox", tags=["capture inbox"])


def _client(request: Request) -> CaptureInboxClient:
    client = getattr(request.app.state, "capture_inbox", None)
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="La boîte de capture n’est pas configurée.",
        )
    return client


@router.post(
    "/sync",
    response_model=CaptureInboxSyncResult,
    operation_id="sync_capture_inbox",
    responses={
        status.HTTP_502_BAD_GATEWAY: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
async def sync_capture_inbox(request: Request) -> CaptureInboxSyncResult:
    client = _client(request)
    try:
        captures = await client.list_captures()
        imported = await run_in_threadpool(
            capture_inbox.imported_capture_ids,
            [capture.id for capture in captures],
        )
        remaining = []
        acknowledged = 0
        for item in captures:
            if item.id in imported:
                await client.acknowledge(str(item.id))
                acknowledged += 1
            else:
                remaining.append(item)
    except CaptureInboxUnavailableError as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from error

    return CaptureInboxSyncResult(captures=remaining, acknowledged_imports=acknowledged)


@router.post(
    "/import",
    response_model=CaptureInboxImportResult,
    operation_id="import_capture",
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_502_BAD_GATEWAY: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
async def import_capture(body: CaptureInboxImportRequest, request: Request) -> CaptureInboxImportResult:
    client = _client(request)
    receipt = await run_in_threadpool(
        capture_inbox.capture_receipt,
        body.capture_id,
    )
    already_imported = receipt is not None
    franchise_id = receipt[0] if receipt is not None else body.franchise_id
    source = None

    if not already_imported:
        try:
            captures = await client.list_captures()
        except CaptureInboxUnavailableError as error:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from error

        item = next((capture for capture in captures if capture.id == body.capture_id), None)
        if item is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Capture introuvable dans la boîte.")

        source_request = SourceCreateRequest(
            url=item.url,
            title=body.title or item.label,
            anime_entry_id=body.anime_entry_id,
        )
        try:
            source, franchise_id, already_imported = await run_in_threadpool(
                sources.import_captured_source,
                str(body.capture_id),
                body.franchise_id,
                source_request,
            )
        except SourceNotFoundError as error:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
        except SourceContextError as error:
            raise RequestValidationError([
                {"type": "value_error", "loc": ("body", "anime_entry_id"), "msg": str(error)},
            ]) from error

    acknowledgement_pending = False
    try:
        await client.acknowledge(str(body.capture_id))
    except CaptureInboxUnavailableError:
        acknowledgement_pending = True

    return CaptureInboxImportResult(
        capture_id=body.capture_id,
        franchise_id=franchise_id,
        source=source,
        already_imported=already_imported,
        acknowledgement_pending=acknowledgement_pending,
    )
