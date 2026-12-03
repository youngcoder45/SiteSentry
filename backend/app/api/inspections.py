"""Inspection workflow API endpoints: uploads, analysis, reports, and review."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.ai.providers.base import (
    MalformedOutputError,
    ProviderError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from app.api.deps import (
    build_workflow,
    get_session,
    get_storage,
    provide_ocr_backend,
)
from app.api.mime import (
    UnsupportedMediaTypeError,
    resolve_document_mime,
    resolve_photograph_mime,
)
from app.core.config import Settings, get_settings
from app.schemas import HumanReview, Inspection, InspectionReport, SourceType
from app.schemas.api import InspectionCreate, InspectionDetail, ReviewCreate
from app.services.documents.extractor import (
    DocumentExtractionResponse,
    DocumentTooLargeError,
)
from app.services.documents.ocr import OCRBackend
from app.services.documents.pdf_reader import DocumentIngestionError
from app.services.images.analyzer import ImageAnalysisResponse, ImageTooLargeError
from app.services.images.preprocessing import ImageValidationError
from app.services.inspections import (
    DuplicateArtifactError,
    FindingNotFoundError,
    InspectionNotFoundError,
    ProjectNotFoundError,
)
from app.services.storage import FileStorage

router = APIRouter(prefix="/api/inspections", tags=["inspections"])

_WORKFLOW_ERRORS = (
    ProjectNotFoundError,
    InspectionNotFoundError,
    FindingNotFoundError,
    DuplicateArtifactError,
    DocumentTooLargeError,
    ImageTooLargeError,
    DocumentIngestionError,
    ImageValidationError,
    ProviderError,
)


def _to_http_error(exc: Exception) -> HTTPException:
    """Translate workflow failures into consistent HTTP responses."""
    if isinstance(
        exc, (ProjectNotFoundError, InspectionNotFoundError, FindingNotFoundError)
    ):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, DuplicateArtifactError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, (DocumentTooLargeError, ImageTooLargeError)):
        return HTTPException(status_code=413, detail=str(exc))
    if isinstance(exc, (DocumentIngestionError, ImageValidationError)):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, ProviderTimeoutError):
        return HTTPException(status_code=504, detail=str(exc))
    if isinstance(exc, ProviderUnavailableError):
        return HTTPException(status_code=503, detail=str(exc))
    if isinstance(exc, (MalformedOutputError, ProviderError)):
        return HTTPException(status_code=502, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


@router.post("", response_model=Inspection, status_code=201, summary="Create an inspection")
def create_inspection(
    payload: InspectionCreate,
    session: Annotated[Session, Depends(get_session)],
    storage: Annotated[FileStorage, Depends(get_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Inspection:
    workflow = build_workflow(session, storage, settings)
    try:
        return workflow.create_inspection(**payload.model_dump())
    except _WORKFLOW_ERRORS as exc:
        raise _to_http_error(exc) from exc


@router.get("", response_model=list[Inspection], summary="List inspections for a project")
def list_inspections(
    session: Annotated[Session, Depends(get_session)],
    storage: Annotated[FileStorage, Depends(get_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
    project_id: str | None = None,
) -> list[Inspection]:
    workflow = build_workflow(session, storage, settings)
    try:
        return workflow.list_inspections(project_id)
    except _WORKFLOW_ERRORS as exc:
        raise _to_http_error(exc) from exc


@router.get(
    "/{inspection_id}",
    response_model=InspectionDetail,
    summary="Get an inspection with artifacts, observations, findings, and reviews",
)
def get_inspection(
    inspection_id: str,
    session: Annotated[Session, Depends(get_session)],
    storage: Annotated[FileStorage, Depends(get_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InspectionDetail:
    workflow = build_workflow(session, storage, settings)
    try:
        return workflow.get_inspection_detail(inspection_id)
    except _WORKFLOW_ERRORS as exc:
        raise _to_http_error(exc) from exc


@router.post(
    "/{inspection_id}/documents",
    response_model=DocumentExtractionResponse,
    status_code=201,
    summary="Upload and extract a project document",
)
def upload_document(
    inspection_id: str,
    file: Annotated[UploadFile, File(description="PDF, image, or text document")],
    source_type: Annotated[SourceType, Form(description="Document role in the reconciliation")],
    session: Annotated[Session, Depends(get_session)],
    storage: Annotated[FileStorage, Depends(get_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
    ocr_backend: Annotated[OCRBackend, Depends(provide_ocr_backend)],
) -> DocumentExtractionResponse:
    if source_type == SourceType.PHOTOGRAPH:
        raise HTTPException(
            status_code=422,
            detail="Document uploads accept purchase_order, delivery_challan, or specification.",
        )
    raw_filename = file.filename or "document.pdf"
    try:
        mime_type = resolve_document_mime(file.content_type, raw_filename)
    except UnsupportedMediaTypeError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc

    workflow = build_workflow(session, storage, settings, ocr_backend=ocr_backend)
    try:
        return workflow.upload_document(
            inspection_id,
            file_bytes=file.file.read(),
            filename=raw_filename,
            mime_type=mime_type,
            source_type=source_type,
        )
    except _WORKFLOW_ERRORS as exc:
        raise _to_http_error(exc) from exc


@router.post(
    "/{inspection_id}/photographs",
    response_model=ImageAnalysisResponse,
    status_code=201,
    summary="Upload and analyze a site photograph",
)
def upload_photograph(
    inspection_id: str,
    file: Annotated[UploadFile, File(description="Site photograph (JPEG, PNG, WEBP)")],
    session: Annotated[Session, Depends(get_session)],
    storage: Annotated[FileStorage, Depends(get_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
    ocr_backend: Annotated[OCRBackend, Depends(provide_ocr_backend)],
    location_hint: Annotated[str | None, Form()] = None,
) -> ImageAnalysisResponse:
    raw_filename = file.filename or "photograph.jpg"
    try:
        mime_type = resolve_photograph_mime(file.content_type, raw_filename)
    except UnsupportedMediaTypeError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc

    workflow = build_workflow(session, storage, settings, ocr_backend=ocr_backend)
    try:
        return workflow.upload_photograph(
            inspection_id,
            file_bytes=file.file.read(),
            filename=raw_filename,
            mime_type=mime_type,
            location_hint=location_hint,
        )
    except _WORKFLOW_ERRORS as exc:
        raise _to_http_error(exc) from exc


@router.post(
    "/{inspection_id}/analyze",
    response_model=InspectionReport,
    summary="Run deterministic reconciliation and return the report",
)
def analyze_inspection(
    inspection_id: str,
    session: Annotated[Session, Depends(get_session)],
    storage: Annotated[FileStorage, Depends(get_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InspectionReport:
    workflow = build_workflow(session, storage, settings)
    try:
        return workflow.analyze(inspection_id)
    except _WORKFLOW_ERRORS as exc:
        raise _to_http_error(exc) from exc


@router.get(
    "/{inspection_id}/report",
    response_model=InspectionReport,
    summary="Get the stored inspection report",
)
def get_report(
    inspection_id: str,
    session: Annotated[Session, Depends(get_session)],
    storage: Annotated[FileStorage, Depends(get_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InspectionReport:
    workflow = build_workflow(session, storage, settings)
    try:
        return workflow.get_report(inspection_id)
    except _WORKFLOW_ERRORS as exc:
        raise _to_http_error(exc) from exc


@router.post(
    "/{inspection_id}/review",
    response_model=HumanReview,
    status_code=201,
    summary="Record a human review decision for a finding",
)
def submit_review(
    inspection_id: str,
    payload: ReviewCreate,
    session: Annotated[Session, Depends(get_session)],
    storage: Annotated[FileStorage, Depends(get_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> HumanReview:
    workflow = build_workflow(session, storage, settings)
    try:
        return workflow.submit_review(
            inspection_id,
            payload.finding_id,
            reviewer_id=payload.reviewer_id,
            decision=payload.decision,
            rationale=payload.rationale,
            override_value=payload.override_value,
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=(
                "Review decision is invalid; a rationale is required for rejected or "
                "needs_followup decisions."
            ),
        ) from exc
    except _WORKFLOW_ERRORS as exc:
        raise _to_http_error(exc) from exc
