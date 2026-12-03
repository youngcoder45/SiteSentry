"""OCR backend interface and Tesseract implementation with graceful unavailability handling."""

import shutil
from io import BytesIO
from typing import Protocol

import pytesseract
from PIL import Image as PILImage
from PIL import UnidentifiedImageError
from pydantic import BaseModel, Field


class OCRResult(BaseModel):
    """Structured output returned by an OCR engine for a single image or page."""

    text: str = ""
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)


class OCRBackend(Protocol):
    """Protocol allowing deterministic test OCR backends or real OCR engines."""

    def extract_text(self, image_bytes: bytes) -> OCRResult:
        """Extract text and optional mean confidence from raw image bytes."""
        ...


class TesseractOCRBackend:
    """OCR engine backed by local Tesseract binary via pytesseract."""

    def is_available(self) -> bool:
        """Check whether the tesseract binary is installed on PATH."""
        return shutil.which("tesseract") is not None

    def extract_text(self, image_bytes: bytes) -> OCRResult:
        if not self.is_available():
            return OCRResult(
                text="",
                confidence=None,
                warnings=[
                    "Tesseract OCR binary is not installed; OCR-dependent content (scanned pages and equipment labels) could not be processed."
                ],
            )

        try:
            with PILImage.open(BytesIO(image_bytes)) as img:
                rgb_img = img.convert("RGB")
                text = pytesseract.image_to_string(rgb_img).strip()
                data = pytesseract.image_to_data(
                    rgb_img, output_type=pytesseract.Output.DICT
                )
        except (UnidentifiedImageError, OSError, pytesseract.TesseractError) as exc:
            return OCRResult(
                text="",
                confidence=None,
                warnings=[f"OCR processing failed: {type(exc).__name__}"],
            )

        confidences: list[float] = []
        for raw_conf, word in zip(
            data.get("conf", []), data.get("text", []), strict=False
        ):
            if not str(word).strip():
                continue
            try:
                conf_val = float(raw_conf)
            except (TypeError, ValueError):
                continue
            if conf_val >= 0:
                confidences.append(min(1.0, max(0.0, conf_val / 100.0)))

        mean_conf = sum(confidences) / len(confidences) if confidences else None
        return OCRResult(text=text, confidence=mean_conf)
