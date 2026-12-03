"""Document ingestion and extraction API endpoints."""

from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.ai.providers.base import (
    MalformedOutputError,
    ProviderError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from app.ai.providers.factory import get_ai_provider
from app.core.config import Settings, get_settings
from app.schemas import SourceType
from app.services.documents.extractor import (
    DocumentExtractionResponse,
    DocumentIntelligenceService,
    DocumentSourceType,
    DocumentTooLargeError,
)
from app.services.documents.pdf_reader import DocumentIngestionError

router = APIRouter(prefix="/api/documents", tags=["documents"])

ALLOWED_DOCUMENT_MIME_TYPES: set[str] = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "text/plain",
}

EXTENSION_MIME_MAP: dict[str, Literal["application/pdf", "image/png", "image/jpeg", "text/plain"]] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".txt": "text/plain",
}


def _resolve_document_mime(
    content_type: str | None, filename: str
) -> Literal["application/pdf", "image/png", "image/jpeg", "text/plain"]:
    if content_type in ALLOWED_DOCUMENT_MIME_TYPES:
        return content_type  # type: ignore[return-value]
    if content_type in {None, "", "application/octet-stream"}:
        ext = Path(filename).suffix.lower()
        if ext in EXTENSION_MIME_MAP:
            return EXTENSION_MIME_MAP[ext]
    raise HTTPException(
        status_code=415,
        detail="Unsupported document type. Allowed types: PDF, PNG, JPEG, or plain text.",
    )


def _validate_document_source_type(source_type: SourceType) -> DocumentSourceType:
    if source_type == SourceType.PHOTOGRAPH:
        raise HTTPException(
            status_code=422,
            detail="Document extraction accepts purchase_order, delivery_challan, or specification.",
        )
    return source_type  # type: ignore[return-value]


@router.post(
    "/extract",
    response_model=DocumentExtractionResponse,
    summary="Extract structured equipment records from an uploaded project document",
)
async def extract_document(
    file: Annotated[UploadFile, File(description="PDF, image, or text project document")],
    source_type: Annotated[
        SourceType, Form(description="Document type: purchase_order, delivery_challan, or specification")
    ],
    settings: Annotated[Settings, Depends(get_settings)],
    project_id: Annotated[str, Form()] = "proj_default",
    inspection_id: Annotated[str | None, Form()] = None,
) -> DocumentExtractionResponse:
    """Ingest a project document and extract structured records with page-level evidence."""
    doc_source_type = _validate_document_source_type(source_type)
    raw_filename = Path(file.filename or "document.pdf").name
    mime_type = _resolve_document_mime(file.content_type, raw_filename)
    file_bytes = await file.read()

    try:
        provider = get_ai_provider(settings)
        service = DocumentIntelligenceService(
            ai_provider=provider,
            max_upload_size_mb=settings.max_upload_size_mb,
        )
        return service.extract_from_bytes(
            file_bytes=file_bytes,
            filename=raw_filename,
            mime_type=mime_type,
            source_type=doc_source_type,
            project_id=project_id,
            inspection_id=inspection_id,
        )
    except DocumentTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except (DocumentIngestionError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProviderTimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except ProviderUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (MalformedOutputError, ProviderError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
