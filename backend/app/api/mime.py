"""Shared upload MIME resolution and allow-lists for API endpoints."""

from pathlib import Path
from typing import Literal

DocumentMimeType = Literal["application/pdf", "image/png", "image/jpeg", "text/plain"]
PhotographMimeType = Literal["image/jpeg", "image/png", "image/webp"]

ALLOWED_DOCUMENT_MIME_TYPES = frozenset(
    {"application/pdf", "image/png", "image/jpeg", "text/plain"}
)
ALLOWED_PHOTOGRAPH_MIME_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})

DOCUMENT_EXTENSION_MIME: dict[str, DocumentMimeType] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".txt": "text/plain",
}
PHOTOGRAPH_EXTENSION_MIME: dict[str, PhotographMimeType] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

GENERIC_CONTENT_TYPES = frozenset({None, "", "application/octet-stream"})


class UnsupportedMediaTypeError(ValueError):
    """Raised when an upload's declared content type or extension is not allowed."""


def resolve_document_mime(
    content_type: str | None, filename: str
) -> DocumentMimeType:
    """Determine the document MIME type from the header, falling back to extension."""
    if content_type in ALLOWED_DOCUMENT_MIME_TYPES:
        return content_type  # type: ignore[return-value]
    if content_type in GENERIC_CONTENT_TYPES:
        extension = Path(filename).suffix.lower()
        if extension in DOCUMENT_EXTENSION_MIME:
            return DOCUMENT_EXTENSION_MIME[extension]
    raise UnsupportedMediaTypeError(
        "Unsupported document type. Allowed types: PDF, PNG, JPEG, or plain text."
    )


def resolve_photograph_mime(
    content_type: str | None, filename: str
) -> PhotographMimeType:
    """Determine the photograph MIME type from the header, falling back to extension."""
    if content_type in ALLOWED_PHOTOGRAPH_MIME_TYPES:
        return content_type  # type: ignore[return-value]
    if content_type in GENERIC_CONTENT_TYPES:
        extension = Path(filename).suffix.lower()
        if extension in PHOTOGRAPH_EXTENSION_MIME:
            return PHOTOGRAPH_EXTENSION_MIME[extension]
    raise UnsupportedMediaTypeError(
        "Unsupported photograph type. Allowed types: JPEG, PNG, or WEBP."
    )
