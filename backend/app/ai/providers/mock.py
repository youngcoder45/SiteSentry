"""Deterministic mock AI provider for offline development and testing."""

from app.ai.providers.base import AIProvider, ExtractionResult, ProviderHealth


class MockAIProvider(AIProvider):
    """Synthetic AI provider that operates offline without external API calls."""

    @property
    def name(self) -> str:
        return "mock"

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name=self.name,
            mode="offline-synthetic",
            ready=True,
            detail="Mock provider active; no external API calls will be made.",
        )

    def extract_document_fields(
        self, text: str, document_type: str
    ) -> ExtractionResult:
        """Return an explicit Phase 0 stub result without fabricating findings."""
        return ExtractionResult(
            provider=self.name,
            model_id="mock-v0",
            data={
                "document_type": document_type,
                "status": "not_implemented_in_phase_0",
                "input_length": len(text),
            },
            warnings=["Mock document extraction stub (full pipeline scheduled in Phase 2)."],
        )

    def analyze_equipment_image(
        self, image_bytes: bytes, mime_type: str
    ) -> ExtractionResult:
        """Return an explicit Phase 0 stub result without fabricating observations."""
        return ExtractionResult(
            provider=self.name,
            model_id="mock-v0",
            data={
                "mime_type": mime_type,
                "status": "not_implemented_in_phase_0",
                "byte_length": len(image_bytes),
            },
            warnings=["Mock visual extraction stub (full pipeline scheduled in Phase 3)."],
        )
