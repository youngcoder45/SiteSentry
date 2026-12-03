"""Deterministic mock AI provider for offline development and testing."""

from app.ai.providers.base import AIProvider, ExtractionResult, ProviderHealth
from app.services.documents.parser import parse_document_text


class MockAIProvider(AIProvider):
    """Offline AI provider using deterministic parsing for documents and explicit stubs for vision."""

    @property
    def name(self) -> str:
        return "mock"

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name=self.name,
            mode="offline-deterministic",
            ready=True,
            detail="Mock provider active; deterministic document parsing enabled without API calls.",
        )

    def extract_document_fields(
        self, text: str, document_type: str
    ) -> ExtractionResult:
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
        self, image_bytes: bytes, mime_type: str
    ) -> ExtractionResult:
        """Return an explicit Phase 3 stub result without fabricating observations."""
        return ExtractionResult(
            provider=self.name,
            model_id="mock-v0",
            data={
                "mime_type": mime_type,
                "status": "not_implemented_before_phase_3",
                "byte_length": len(image_bytes),
            },
            warnings=["Mock visual extraction stub (full pipeline scheduled in Phase 3)."],
        )
