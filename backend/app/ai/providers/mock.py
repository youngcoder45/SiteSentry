"""Deterministic mock AI provider for offline development and testing."""

from app.ai.providers.base import (
    AIProvider,
    ExtractionResult,
    ObservedLabel,
    ProviderHealth,
    VisualAnalysisOutput,
)
from app.schemas import ConditionStatus
from app.services.documents.parser import parse_document_text
from app.services.images.label_parser import parse_label_text


class MockAIProvider(AIProvider):
    """Offline provider using deterministic parsing for documents and label OCR text.

    The mock provider cannot see pixels. It therefore analyzes only the OCR text the
    pipeline supplies and never invents visual attributes, quantities, or damage.
    """

    @property
    def name(self) -> str:
        return "mock"

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name=self.name,
            mode="offline-deterministic",
            ready=True,
            detail=(
                "Mock provider active; deterministic document and label parsing enabled "
                "without API calls."
            ),
        )

    def extract_document_fields(self, text: str, document_type: str) -> ExtractionResult:
        """Extract structured equipment records deterministically without fabricating fields."""
        parsed = parse_document_text(text=text, document_type=document_type)
        return ExtractionResult(
            provider=self.name,
            model_id="mock-deterministic-v1",
            data=parsed.model_dump(mode="json"),
            raw_text=text,
            warnings=parsed.warnings,
        )

    def analyze_equipment_image(
        self, image_bytes: bytes, mime_type: str, ocr_text: str | None = None
    ) -> ExtractionResult:
        """Derive visual attributes from supplied OCR label text only."""
        parsed = parse_label_text(ocr_text or "")
        warnings = [
            "Offline deterministic label parser used; no cloud vision inference was performed."
        ]
        if not ocr_text or not ocr_text.strip():
            warnings.append(
                "No OCR label text was available; no visual attributes could be extracted."
            )

        labels: list[ObservedLabel] = []
        if not parsed.is_empty:
            labels.append(
                ObservedLabel(
                    manufacturer=parsed.manufacturer,
                    model_number=parsed.model_number,
                    serial_number=parsed.serial_numbers[0] if parsed.serial_numbers else None,
                    destination=parsed.destination,
                    field_confidences={
                        key: value
                        for key, value in parsed.field_confidences.items()
                        if key != "quantity"
                    },
                )
            )

        lowered = (ocr_text or "").lower()
        condition = ConditionStatus.UNKNOWN
        if "damaged" in lowered or "crushed" in lowered:
            condition = ConditionStatus.DAMAGED_PACKAGING

        output = VisualAnalysisOutput(
            labels=labels,
            observed_condition=condition,
            damage_indicators=[],
            visible_unit_count=None,
            count_method=None,
            quantity_is_sufficiently_observable=False,
            notes=None,
            warnings=warnings,
        )
        return ExtractionResult(
            provider=self.name,
            model_id="mock-visual-deterministic-v1",
            data=output.model_dump(mode="json"),
            raw_text=ocr_text,
            warnings=warnings,
        )
