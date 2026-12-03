"""End-to-end document intelligence orchestration with page-level evidence provenance."""

import hashlib
from typing import Literal

from pydantic import Field, ValidationError

from app.ai.providers.base import AIProvider, DocumentExtractionOutput, ExtractedDocumentItem
from app.schemas import (
    ArtifactStatus,
    Document,
    Equipment,
    Evidence,
    Observation,
    ObservationRole,
    SiteSentryModel,
    SourceType,
    new_id,
    validate_safe_filename,
)
from app.services.documents.ocr import OCRBackend
from app.services.documents.pdf_reader import (
    ExtractedDocumentPages,
    PageText,
    read_document_pages,
)

DocumentSourceType = Literal[
    SourceType.PURCHASE_ORDER,
    SourceType.DELIVERY_CHALLAN,
    SourceType.SPECIFICATION,
]


class DocumentTooLargeError(Exception):
    """Raised when an uploaded document exceeds MAX_UPLOAD_SIZE_MB."""


class DocumentExtractionResponse(SiteSentryModel):
    """Structured result returned after ingesting and extracting a project document."""

    document: Document
    pages: list[PageText]
    observations: list[Observation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def _resolve_observation_role(source_type: DocumentSourceType) -> ObservationRole:
    if source_type == SourceType.DELIVERY_CHALLAN:
        return ObservationRole.DELIVERY_RECORD
    return ObservationRole.EXPECTED_RECORD


def _find_best_page_number(
    item: ExtractedDocumentItem, pages: ExtractedDocumentPages
) -> int:
    """Resolve a valid 1-based page number from item metadata or snippet matching."""
    if item.page_number is not None and 1 <= item.page_number <= pages.page_count:
        return item.page_number

    candidates = [
        v
        for v in (item.model_number, item.purchase_order_number, item.manufacturer, item.serial_number)
        if v
    ]
    for page in pages.pages:
        lower_text = page.text.lower()
        if any(candidate.lower() in lower_text for candidate in candidates):
            return page.page_number

    return 1


def _build_observation(
    item: ExtractedDocumentItem,
    document: Document,
    inspection_id: str,
    pages: ExtractedDocumentPages,
    provider_name: str,
    model_id: str,
    extra_warnings: list[str],
) -> Observation:
    page_number = _find_best_page_number(item, pages)
    page_info = pages.pages[page_number - 1]

    field_confs = dict(item.field_confidences)
    if page_info.used_ocr and page_info.ocr_confidence is not None:
        for key, score in field_confs.items():
            field_confs[key] = round(min(score, page_info.ocr_confidence), 4)

    mean_conf = (
        round(sum(field_confs.values()) / len(field_confs), 4)
        if field_confs
        else page_info.ocr_confidence
    )

    snippet = item.source_snippet
    if not snippet and page_info.text:
        snippet = page_info.text[:400]

    equipment = Equipment(
        project_id=document.project_id,
        name=item.name,
        category=item.category,
        manufacturer=item.manufacturer,
        model_number=item.model_number,
        serial_number=item.serial_number,
        quantity=item.quantity,
        unit=item.unit,
        destination=item.destination,
        purchase_order_ref=item.purchase_order_number,
        expected_delivery_date=item.delivery_date,
        specifications=item.specifications,
    )

    evidence = Evidence(
        source_id=document.document_id,
        source_type=document.source_type,
        page_number=page_number,
        attribute_name="equipment_record",
        extracted_text=snippet,
        extraction_confidence=mean_conf,
        notes="OCR fallback used on this page." if page_info.used_ocr else None,
    )

    return Observation(
        inspection_id=inspection_id,
        source_id=document.document_id,
        source_type=document.source_type,
        observation_role=_resolve_observation_role(document.source_type),
        equipment=equipment,
        extraction_confidence=mean_conf,
        field_confidences=field_confs,
        evidence=[evidence],
        provider_name=provider_name,
        model_id=model_id,
        warnings=list(extra_warnings),
    )


class DocumentIntelligenceService:
    """Coordinates document ingestion, page-level OCR fallback, and structured extraction."""

    def __init__(
        self,
        ai_provider: AIProvider,
        ocr_backend: OCRBackend | None = None,
        max_upload_size_mb: int = 25,
    ) -> None:
        self._ai_provider = ai_provider
        self._ocr_backend = ocr_backend
        self._max_upload_bytes = max_upload_size_mb * 1024 * 1024

    def extract_from_bytes(
        self,
        *,
        file_bytes: bytes,
        filename: str,
        mime_type: Literal["application/pdf", "image/png", "image/jpeg", "text/plain"],
        source_type: DocumentSourceType,
        project_id: str,
        inspection_id: str | None = None,
    ) -> DocumentExtractionResponse:
        """Validate, ingest, extract, and map document records with page provenance."""
        if len(file_bytes) > self._max_upload_bytes:
            raise DocumentTooLargeError(
                f"Document exceeds maximum allowed size of {self._max_upload_bytes // (1024 * 1024)} MB."
            )

        safe_name = validate_safe_filename(filename)
        digest = hashlib.sha256(file_bytes).hexdigest()
        doc_id = new_id("doc")
        effective_inspection_id = inspection_id or new_id("insp")

        pages = read_document_pages(
            file_bytes=file_bytes,
            mime_type=mime_type,
            ocr_backend=self._ocr_backend,
        )

        document = Document(
            document_id=doc_id,
            project_id=project_id,
            inspection_id=inspection_id,
            source_type=source_type,
            filename=safe_name,
            mime_type=mime_type,
            file_size_bytes=len(file_bytes),
            sha256=digest,
            page_count=pages.page_count,
            storage_key=f"projects/{project_id}/documents/{doc_id}/{safe_name}",
            parse_status=ArtifactStatus.PROCESSED,
        )

        combined_warnings = list(pages.warnings)
        tagged_text = pages.format_for_extraction()

        if not tagged_text.strip():
            combined_warnings.append(
                "Document yielded no readable text; no equipment records could be extracted."
            )
            return DocumentExtractionResponse(
                document=document,
                pages=pages.pages,
                observations=[],
                warnings=combined_warnings,
            )

        raw_result = self._ai_provider.extract_document_fields(
            text=tagged_text,
            document_type=source_type.value,
        )
        try:
            structured = DocumentExtractionOutput.model_validate(raw_result.data)
        except ValidationError as exc:
            raise ValueError("AI provider returned invalid document extraction payload.") from exc

        combined_warnings.extend(raw_result.warnings)
        for w in structured.warnings:
            if w not in combined_warnings:
                combined_warnings.append(w)

        observations = [
            _build_observation(
                item=item,
                document=document,
                inspection_id=effective_inspection_id,
                pages=pages,
                provider_name=raw_result.provider,
                model_id=raw_result.model_id,
                extra_warnings=pages.pages[_find_best_page_number(item, pages) - 1].warnings,
            )
            for item in structured.items
        ]

        return DocumentExtractionResponse(
            document=document,
            pages=pages.pages,
            observations=observations,
            warnings=combined_warnings,
        )
