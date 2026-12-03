"""Photograph validation and preprocessing for multimodal analysis and label OCR.

Pillow is used rather than OpenCV: resizing, EXIF normalization, grayscale conversion,
and contrast stretching cover the Phase 3 needs without adding a heavy dependency.
"""

from dataclasses import dataclass, field
from io import BytesIO

from PIL import Image as PILImage
from PIL import ImageOps, UnidentifiedImageError

ALLOWED_IMAGE_MIME_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
MIME_BY_PIL_FORMAT = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
}

MIN_DIMENSION_PX = 200
LOW_RESOLUTION_EDGE_PX = 1000
MAX_ANALYSIS_EDGE_PX = 1600
MIN_OCR_EDGE_PX = 1600
MAX_OCR_EDGE_PX = 2400
MAX_OCR_UPSCALE_FACTOR = 3.0
ANALYSIS_JPEG_QUALITY = 90


class ImageValidationError(Exception):
    """Raised when an uploaded photograph cannot be decoded or is too small to inspect."""


@dataclass(frozen=True)
class PreparedImage:
    """Normalized photograph representations ready for OCR and vision analysis."""

    width_px: int
    height_px: int
    source_format: str
    source_mime_type: str
    analysis_bytes: bytes
    analysis_mime_type: str
    ocr_bytes: bytes
    resized: bool
    low_resolution: bool
    warnings: list[str] = field(default_factory=list)


def _decode(file_bytes: bytes) -> tuple[PILImage.Image, str, list[str]]:
    """Verify and decode the upload, returning an upright RGB image and its format."""
    if not file_bytes:
        raise ImageValidationError("Uploaded photograph is empty.")

    try:
        with PILImage.open(BytesIO(file_bytes)) as probe:
            probe.verify()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ImageValidationError(
            "Uploaded photograph is not a decodable image; file may be corrupted."
        ) from exc

    try:
        with PILImage.open(BytesIO(file_bytes)) as img:
            source_format = (img.format or "").upper()
            if source_format not in MIME_BY_PIL_FORMAT:
                raise ImageValidationError(
                    f"Unsupported image format '{source_format or 'unknown'}'. "
                    "Allowed formats: JPEG, PNG, WEBP."
                )
            upright = ImageOps.exif_transpose(img)
            upright.load()
            return upright.convert("RGB"), source_format, []
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        if isinstance(exc, ImageValidationError):
            raise
        raise ImageValidationError(
            "Uploaded photograph could not be decoded for processing."
        ) from exc


def _encode_analysis(image: PILImage.Image) -> bytes:
    scaled = image.copy()
    scaled.thumbnail((MAX_ANALYSIS_EDGE_PX, MAX_ANALYSIS_EDGE_PX))
    buffer = BytesIO()
    scaled.save(buffer, format="JPEG", quality=ANALYSIS_JPEG_QUALITY)
    return buffer.getvalue()


def _encode_ocr(image: PILImage.Image) -> bytes:
    """Prepare a grayscale, contrast-stretched, upscaled image for label OCR."""
    gray = ImageOps.autocontrast(image.convert("L"))
    longest_edge = max(gray.size)
    if longest_edge < MIN_OCR_EDGE_PX:
        scale = min(MAX_OCR_EDGE_PX / longest_edge, MAX_OCR_UPSCALE_FACTOR)
        gray = gray.resize(
            (max(1, round(gray.width * scale)), max(1, round(gray.height * scale))),
            PILImage.Resampling.LANCZOS,
        )
    buffer = BytesIO()
    gray.save(buffer, format="PNG")
    return buffer.getvalue()


def prepare_photograph(file_bytes: bytes, declared_mime_type: str | None = None) -> PreparedImage:
    """Validate an upload and build normalized analysis and OCR representations."""
    image, source_format, warnings = _decode(file_bytes)
    source_mime_type = MIME_BY_PIL_FORMAT[source_format]
    width_px, height_px = image.size

    if min(width_px, height_px) < MIN_DIMENSION_PX:
        raise ImageValidationError(
            f"Photograph resolution {width_px}x{height_px} is too small to inspect; "
            f"minimum supported dimension is {MIN_DIMENSION_PX}px."
        )

    if declared_mime_type and declared_mime_type != source_mime_type:
        warnings.append(
            f"Declared content type '{declared_mime_type}' does not match decoded format "
            f"'{source_mime_type}'; the decoded format is authoritative."
        )

    low_resolution = min(width_px, height_px) < LOW_RESOLUTION_EDGE_PX
    if low_resolution:
        warnings.append(
            f"Photograph resolution {width_px}x{height_px} is low; label text may be unreadable."
        )

    analysis_bytes = _encode_analysis(image)
    resized = max(width_px, height_px) > MAX_ANALYSIS_EDGE_PX

    return PreparedImage(
        width_px=width_px,
        height_px=height_px,
        source_format=source_format,
        source_mime_type=source_mime_type,
        analysis_bytes=analysis_bytes,
        analysis_mime_type="image/jpeg",
        ocr_bytes=_encode_ocr(image),
        resized=resized,
        low_resolution=low_resolution,
        warnings=warnings,
    )
