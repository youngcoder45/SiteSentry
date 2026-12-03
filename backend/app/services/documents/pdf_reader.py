"""PDF, image-document, and plain-text ingestion with page-level OCR fallback."""

from io import BytesIO

import fitz  # PyMuPDF
from PIL import Image as PILImage
from PIL import UnidentifiedImageError
from pydantic import BaseModel, Field

from app.services.documents.ocr import OCRBackend, TesseractOCRBackend

MIN_NATIVE_TEXT_CHARS = 20


class DocumentIngestionError(Exception):
    """Raised when an uploaded document cannot be opened or decoded."""


class PageText(BaseModel):
    """Extracted text and provenance metadata for a single document page."""

    page_number: int = Field(ge=1)
    text: str = ""
    used_ocr: bool = False
    ocr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)


class ExtractedDocumentPages(BaseModel):
    """All extracted pages for a document."""

    page_count: int = Field(ge=1)
    pages: list[PageText]
    warnings: list[str] = Field(default_factory=list)

    def format_for_extraction(self) -> str:
        """Render page-tagged text so downstream extractors retain page references."""
        blocks = [f"[Page {page.page_number}]\n{page.text}" for page in self.pages if page.text]
        return "\n\n".join(blocks)


def read_document_pages(
    file_bytes: bytes,
    mime_type: str,
    ocr_backend: OCRBackend | None = None,
    min_native_chars: int = MIN_NATIVE_TEXT_CHARS,
) -> ExtractedDocumentPages:
    """Extract page-level text from PDF, image, or plain-text documents."""
    if not file_bytes:
        raise DocumentIngestionError("Uploaded document is empty.")

    backend = ocr_backend or TesseractOCRBackend()

    if mime_type == "application/pdf":
        return _read_pdf(file_bytes, backend, min_native_chars)
    if mime_type == "text/plain":
        text = file_bytes.decode("utf-8", errors="replace").strip()
        return ExtractedDocumentPages(
            page_count=1,
            pages=[PageText(page_number=1, text=text, used_ocr=False)],
        )
    if mime_type in {"image/png", "image/jpeg"}:
        return _read_image_document(file_bytes, backend)

    raise DocumentIngestionError(f"Unsupported document MIME type: {mime_type}")


def _read_pdf(
    file_bytes: bytes,
    ocr_backend: OCRBackend,
    min_native_chars: int,
) -> ExtractedDocumentPages:
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        raise DocumentIngestionError("Unable to open PDF document; file may be corrupted.") from exc

    try:
        if doc.page_count < 1:
            raise DocumentIngestionError("PDF contains zero pages.")

        pages: list[PageText] = []
        doc_warnings: list[str] = []

        for idx in range(doc.page_count):
            page_num = idx + 1
            page = doc.load_page(idx)
            native_text = page.get_text("text").strip()

            if len(native_text) >= min_native_chars:
                pages.append(PageText(page_number=page_num, text=native_text, used_ocr=False))
                continue

            # Low or empty native text indicates a scanned page; fall back to OCR.
            pix = page.get_pixmap(dpi=200)
            ocr_result = ocr_backend.extract_text(pix.tobytes("png"))
            combined_text = ocr_result.text.strip() or native_text
            page_warnings = list(ocr_result.warnings)
            if not combined_text and not page_warnings:
                page_warnings.append(f"Page {page_num} yielded no readable text after OCR fallback.")
            doc_warnings.extend(page_warnings)

            pages.append(
                PageText(
                    page_number=page_num,
                    text=combined_text,
                    used_ocr=True,
                    ocr_confidence=ocr_result.confidence,
                    warnings=page_warnings,
                )
            )

        return ExtractedDocumentPages(
            page_count=doc.page_count,
            pages=pages,
            warnings=doc_warnings,
        )
    finally:
        doc.close()


def _read_image_document(file_bytes: bytes, ocr_backend: OCRBackend) -> ExtractedDocumentPages:
    try:
        with PILImage.open(BytesIO(file_bytes)) as img:
            img.verify()
    except (UnidentifiedImageError, OSError) as exc:
        raise DocumentIngestionError("Uploaded image document is invalid or corrupted.") from exc

    ocr_result = ocr_backend.extract_text(file_bytes)
    warnings = list(ocr_result.warnings)
    if not ocr_result.text.strip() and not warnings:
        warnings.append("Image document yielded no readable OCR text.")

    return ExtractedDocumentPages(
        page_count=1,
        pages=[
            PageText(
                page_number=1,
                text=ocr_result.text.strip(),
                used_ocr=True,
                ocr_confidence=ocr_result.confidence,
                warnings=warnings,
            )
        ],
        warnings=warnings,
    )
