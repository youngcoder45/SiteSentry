"""Photograph intelligence: validation, preprocessing, OCR label reading, and multimodal analysis.

Epistemic rules enforced here (not by prompt text alone):

* Only values explicitly read from label OCR text or reported by the vision model are
  stored; every other equipment field stays ``None``.
* A unit count is accepted only when it can be derived deterministically from distinct
  readable serial numbers. Vision-model guesses are recorded as advisory metadata and
  are never promoted to a verified observation quantity.
* Every observation carries at least one ``Evidence`` item referencing the photograph.
"""

import hashlib
import re
from typing import Literal

from pydantic import Field, ValidationError

from app.ai.providers.base import (
    AIProvider,
    MalformedOutputError,
    ObservedLabel,
    VisualAnalysisOutput,
)
from app.schemas import (
    ArtifactStatus,
    ConfidenceScore,
    Equipment,
    Evidence,
    Image,
    Observation,
    ObservationRole,
    SiteSentryModel,
    SourceType,
    new_id,
    validate_safe_filename,
)
from app.services.documents.ocr import OCRBackend, OCRResult, TesseractOCRBackend
from app.services.images.label_parser import ParsedLabel, parse_label_text
from app.services.images.preprocessing import PreparedImage, prepare_photograph

PhotographMimeType = Literal["image/jpeg", "image/png", "image/webp"]

MIN_SERIALS_FOR_VERIFIED_COUNT = 2
MAX_EVIDENCE_TEXT_CHARS = 4000
DEFAULT_OCR_FIELD_CONFIDENCE = 0.90


class ImageTooLargeError(Exception):
    """Raised when an uploaded photograph exceeds MAX_UPLOAD_SIZE_MB."""


class ImagePreprocessingInfo(SiteSentryModel):
    """Deterministic metadata describing how a photograph was prepared."""

    width_px: int = Field(ge=1)
    height_px: int = Field(ge=1)
    source_format: str
    resized: bool
    low_resolution: bool
    ocr_used: bool
    ocr_confidence: ConfidenceScore | None = None


class ImageAnalysisResponse(SiteSentryModel):
    """Result of analyzing a single construction-site photograph."""

    image: Image
    observation: Observation
    preprocessing: ImagePreprocessingInfo
    label_text: str | None = None
    warnings: list[str] = Field(default_factory=list)


def _merge_warnings(*groups: list[str]) -> list[str]:
    merged: list[str] = []
    for group in groups:
        for warning in group:
            text = warning.strip()
            if text and text not in merged:
                merged.append(text)
    return merged


def _normalize(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())


def _dedupe_values(values: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for value in values:
        key = value.casefold()
        if key in seen:
            continue
        seen.add(key)
        unique.append(value)
    return unique


def _provider_value(labels: list[ObservedLabel], attribute: str) -> str | None:
    for label in labels:
        value = getattr(label, attribute)
        if value:
            return str(value)
    return None


def _provider_field_confidence(
    labels: list[ObservedLabel], attribute: str, adopted_value: str
) -> float | None:
    for label in labels:
        if getattr(label, attribute) == adopted_value:
            score = label.field_confidences.get(attribute)
            if score is not None:
                return float(score)
    return None


def _resolve_value(
    field_name: str,
    ocr_value: str | None,
    provider_value: str | None,
    warnings: list[str],
) -> str | None:
    """Prefer deterministic OCR label text and record disagreements explicitly."""
    if ocr_value and provider_value and _normalize(ocr_value) != _normalize(provider_value):
        warnings.append(
            f"Vision model and OCR label text disagree on {field_name}; "
            "the deterministic OCR value was retained."
        )
    return ocr_value or provider_value


def _clamp_confidence(score: float, ceiling: float | None) -> float:
    bounded = min(max(score, 0.0), 1.0)
    if ceiling is not None:
        bounded = min(bounded, ceiling)
    return round(bounded, 4)


def _build_observation(
    *,
    image: Image,
    inspection_id: str,
    prepared: PreparedImage,
    parsed: ParsedLabel,
    visual: VisualAnalysisOutput,
    ocr_result: OCRResult,
    provider_name: str,
    model_id: str,
) -> Observation:
    """Merge deterministic label text with vision output under explicit epistemic bounds."""
    warnings: list[str] = []
    labels = visual.labels

    manufacturer = _resolve_value(
        "manufacturer", parsed.manufacturer, _provider_value(labels, "manufacturer"), warnings
    )
    model_number = _resolve_value(
        "model_number", parsed.model_number, _provider_value(labels, "model_number"), warnings
    )
    destination = _resolve_value(
        "destination", parsed.destination, _provider_value(labels, "destination"), warnings
    )

    provider_serials = _dedupe_values(
        [label.serial_number for label in labels if label.serial_number]
    )
    serials = parsed.serial_numbers or provider_serials
    primary_serial = serials[0] if serials else None
    if parsed.serial_numbers and provider_serials:
        ocr_keys = {value.casefold() for value in parsed.serial_numbers}
        provider_keys = {value.casefold() for value in provider_serials}
        if not ocr_keys & provider_keys:
            warnings.append(
                "Vision model and OCR label text disagree on serial numbers; "
                "deterministic OCR serials were retained."
            )

    specifications: dict[str, str | int | float | bool] = {}
    quantity: int | None = None
    quantity_observable = False
    count_method: str | None = None

    if parsed.label_declared_quantity is not None:
        specifications["label_declared_quantity"] = parsed.label_declared_quantity

    if serials:
        quantity = len(serials)
        count_method = "distinct_serial_numbers"
        quantity_observable = len(serials) >= MIN_SERIALS_FOR_VERIFIED_COUNT
        specifications["observed_unit_count_method"] = count_method
        if not quantity_observable:
            warnings.append(
                "Only one distinct serial number was readable; this photograph does not "
                "establish the delivery-wide unit count."
            )

    if visual.visible_unit_count is not None and not quantity_observable:
        specifications["vision_estimated_visible_units"] = visual.visible_unit_count
        warnings.append(
            f"Vision model reported approximately {visual.visible_unit_count} visible unit(s); "
            "the estimate is not accepted as a verified count without readable, distinct serial "
            "numbers."
        )

    if parsed.label_declared_quantity is not None and not quantity_observable:
        warnings.append(
            f"A label states a quantity of {parsed.label_declared_quantity}, but printed label "
            "text alone does not establish how many units are physically present."
        )

    for indicator in visual.damage_indicators:
        text = indicator.strip()
        if text:
            warnings.append(f"Visible damage indicator: {text}")

    if not ocr_result.text.strip() and not labels:
        warnings.append("No readable equipment label was detected in this photograph.")

    # Field-level confidence stays tied to the evidence that produced the value.
    ocr_ceiling = ocr_result.confidence
    field_confidences: dict[str, float] = {}
    for field_name, adopted, ocr_value in (
        ("manufacturer", manufacturer, parsed.manufacturer),
        ("model_number", model_number, parsed.model_number),
        ("destination", destination, parsed.destination),
    ):
        if adopted and ocr_value:
            field_confidences[field_name] = _clamp_confidence(
                parsed.field_confidences.get(field_name, DEFAULT_OCR_FIELD_CONFIDENCE),
                ocr_ceiling,
            )
        elif adopted:
            score = _provider_field_confidence(labels, field_name, adopted)
            if score is not None:
                field_confidences[field_name] = _clamp_confidence(score, None)

    if primary_serial and parsed.serial_numbers:
        field_confidences["serial_number"] = _clamp_confidence(
            parsed.field_confidences.get("serial_number", DEFAULT_OCR_FIELD_CONFIDENCE),
            ocr_ceiling,
        )
    if quantity_observable:
        field_confidences["quantity"] = _clamp_confidence(
            parsed.field_confidences.get("serial_number", DEFAULT_OCR_FIELD_CONFIDENCE),
            ocr_ceiling,
        )

    evidence: list[Evidence] = []
    for field_name, value, snippet_key in (
        ("manufacturer", manufacturer, "manufacturer"),
        ("model_number", model_number, "model_number"),
        ("serial_number", primary_serial, "serial_number"),
        ("destination", destination, "destination"),
    ):
        if not value:
            continue
        snippet = parsed.field_snippets.get(snippet_key)
        evidence.append(
            Evidence(
                source_id=image.image_id,
                source_type=SourceType.PHOTOGRAPH,
                attribute_name=field_name,
                extracted_text=(snippet or value)[:MAX_EVIDENCE_TEXT_CHARS],
                extraction_confidence=field_confidences.get(field_name),
                notes=(
                    None
                    if snippet
                    else "Value came from vision output or full-frame label text; "
                    "no per-field crop was localized."
                ),
            )
        )

    if quantity is not None:
        evidence.append(
            Evidence(
                source_id=image.image_id,
                source_type=SourceType.PHOTOGRAPH,
                attribute_name="quantity",
                extracted_text=f"{quantity} distinct readable serial number(s): "
                + ", ".join(serials),
                extraction_confidence=field_confidences.get("quantity"),
                notes="Count derived from distinct readable serial numbers, not from packaging.",
            )
        )

    label_text = ocr_result.text.strip()
    single_region = labels[0].region if len(labels) == 1 else None
    evidence.append(
        Evidence(
            source_id=image.image_id,
            source_type=SourceType.PHOTOGRAPH,
            region=single_region,
            attribute_name="equipment_label",
            extracted_text=label_text[:MAX_EVIDENCE_TEXT_CHARS] or None,
            extraction_confidence=ocr_result.confidence,
            notes=(
                visual.notes
                or (
                    "OCR label text extracted from photograph."
                    if label_text
                    else "No label text was readable in this photograph."
                )
            )[:1000],
        )
    )

    extraction_confidence = (
        round(sum(field_confidences.values()) / len(field_confidences), 4)
        if field_confidences
        else ocr_result.confidence
    )

    equipment = Equipment(
        project_id=image.project_id,
        manufacturer=manufacturer,
        model_number=model_number,
        serial_number=primary_serial,
        quantity=quantity,
        destination=destination,
        specifications=specifications,
    )

    return Observation(
        inspection_id=inspection_id,
        source_id=image.image_id,
        source_type=SourceType.PHOTOGRAPH,
        observation_role=ObservationRole.PHYSICAL_OBSERVATION,
        equipment=equipment,
        observed_condition=visual.observed_condition,
        observed_serial_numbers=serials,
        quantity_is_sufficiently_observable=quantity_observable,
        extraction_confidence=extraction_confidence,
        field_confidences=field_confidences,
        evidence=evidence,
        provider_name=provider_name,
        model_id=model_id,
        warnings=_merge_warnings(warnings),
    )


class ImageIntelligenceService:
    """Coordinates photograph validation, OCR label reading, and multimodal extraction."""

    def __init__(
        self,
        ai_provider: AIProvider,
        ocr_backend: OCRBackend | None = None,
        max_upload_size_mb: int = 25,
    ) -> None:
        self._ai_provider = ai_provider
        self._ocr_backend = ocr_backend
        self._max_upload_bytes = max_upload_size_mb * 1024 * 1024

    def analyze_from_bytes(
        self,
        *,
        file_bytes: bytes,
        filename: str,
        mime_type: PhotographMimeType,
        project_id: str,
        inspection_id: str | None = None,
        location_hint: str | None = None,
    ) -> ImageAnalysisResponse:
        """Validate a photograph, read its label, and record evidence-backed attributes."""
        if len(file_bytes) > self._max_upload_bytes:
            raise ImageTooLargeError(
                f"Photograph exceeds maximum allowed size of "
                f"{self._max_upload_bytes // (1024 * 1024)} MB."
            )

        safe_name = validate_safe_filename(filename)
        prepared = prepare_photograph(file_bytes=file_bytes, declared_mime_type=mime_type)
        ocr_result = self._extract_label_text(prepared.ocr_bytes)
        parsed = parse_label_text(ocr_result.text)

        provider_result = self._ai_provider.analyze_equipment_image(
            image_bytes=prepared.analysis_bytes,
            mime_type=prepared.analysis_mime_type,
            ocr_text=ocr_result.text or None,
        )
        try:
            visual = VisualAnalysisOutput.model_validate(provider_result.data)
        except ValidationError as exc:
            raise MalformedOutputError(
                "AI provider returned an invalid visual analysis payload."
            ) from exc

        image_id = new_id("img")
        image = Image(
            image_id=image_id,
            project_id=project_id,
            inspection_id=inspection_id,
            filename=safe_name,
            mime_type=prepared.source_mime_type,
            file_size_bytes=len(file_bytes),
            sha256=hashlib.sha256(file_bytes).hexdigest(),
            width_px=prepared.width_px,
            height_px=prepared.height_px,
            location_hint=location_hint,
            storage_key=f"projects/{project_id}/images/{image_id}/{safe_name}",
            analysis_status=ArtifactStatus.PROCESSED,
        )

        observation = _build_observation(
            image=image,
            inspection_id=inspection_id or new_id("insp"),
            prepared=prepared,
            parsed=parsed,
            visual=visual,
            ocr_result=ocr_result,
            provider_name=provider_result.provider,
            model_id=provider_result.model_id,
        )

        warnings = _merge_warnings(
            prepared.warnings,
            ocr_result.warnings,
            provider_result.warnings,
            visual.warnings,
            observation.warnings,
        )

        return ImageAnalysisResponse(
            image=image,
            observation=observation,
            preprocessing=ImagePreprocessingInfo(
                width_px=prepared.width_px,
                height_px=prepared.height_px,
                source_format=prepared.source_format,
                resized=prepared.resized,
                low_resolution=prepared.low_resolution,
                ocr_used=bool(ocr_result.text.strip()),
                ocr_confidence=ocr_result.confidence,
            ),
            label_text=ocr_result.text.strip() or None,
            warnings=warnings,
        )

    def _extract_label_text(self, ocr_bytes: bytes) -> OCRResult:
        backend = self._ocr_backend or TesseractOCRBackend()
        try:
            return backend.extract_text(ocr_bytes)
        except Exception as exc:  # noqa: BLE001 - OCR problems must not abort the pipeline
            return OCRResult(
                text="",
                confidence=None,
                warnings=[f"OCR label extraction failed: {type(exc).__name__}"],
            )
