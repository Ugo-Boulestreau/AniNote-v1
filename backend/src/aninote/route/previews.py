"""Lecture explicite des métadonnées d'aperçu d'une URL publique."""

from fastapi import APIRouter, Request

from aninote.models.dossier.documentation import SourcePreviewRequest, SourcePreviewResult


router = APIRouter(prefix="/sources", tags=["sources"])


@router.post("/preview", operation_id="preview_source")
async def preview_source(request: Request, body: SourcePreviewRequest) -> SourcePreviewResult:
    return await request.app.state.previews.fetch(body.url, refresh=body.refresh)
