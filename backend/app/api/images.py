"""Photograph analysis API endpoints."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.ai.providers.base import (
    MalformedOutputError,
    ProviderError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from app.ai.providers.factory import get_ai_provider
from app.api.deps import provide_ocr_backend
from app.api.mime import UnsupportedMediaTypeError, resolve_photograph_mime
from app.core.config import Settings, get_settings
from app.services.documents.ocr import OCRBackend
from app.services.images.analyzer import (
    ImageAnalysisResponse,
    ImageIntelligenceService,
    ImageTooLargeError,
)
from app.services.images.preprocessing import ImageValidationError

router = APIRouter(prefix="/api/images", tags=["images"])

@router.post(
    "/analyze",
    response_model=ImageAnalysisResponse,
    summary="Analyze an uploaded construction-site photograph",
)
async def analyze_photograph(
    file: Annotated[UploadFile, File(description="Site photograph (JPEG, PNG, or WEBP)")],
    settings: Annotated[Settings, Depends(get_settings)],
    ocr_backend: Annotated[OCRBackend, Depends(provide_ocr_backend)],
    project_id: Annotated[str, Form()] = "proj_default",
    inspection_id: Annotated[str | None, Form()] = None,
    location_hint: Annotated[str | None, Form()] = None,
) -> ImageAnalysisResponse:
    """Validate a photograph, read its label, and return evidence-backed observations."""
    raw_filename = Path(file.filename or "photograph.jpg").name
    try:
        mime_type = resolve_photograph_mime(file.content_type, raw_filename)
    except UnsupportedMediaTypeError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    file_bytes = await file.read()

    try:
        provider = get_ai_provider(settings)
        service = ImageIntelligenceService(
            ai_provider=provider,
            ocr_backend=ocr_backend,
            max_upload_size_mb=settings.max_upload_size_mb,
        )
        return service.analyze_from_bytes(
            file_bytes=file_bytes,
            filename=raw_filename,
            mime_type=mime_type,
            project_id=project_id,
            inspection_id=inspection_id,
            location_hint=location_hint,
        )
    except ImageTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except (ImageValidationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProviderTimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except ProviderUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (MalformedOutputError, ProviderError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
