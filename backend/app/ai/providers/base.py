"""AI provider abstraction and error types."""

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field


class ProviderError(Exception):
    """Base error for all AI provider failures."""


class ProviderUnavailableError(ProviderError):
    """Raised when an AI provider cannot be reached or lacks credentials."""


class ProviderTimeoutError(ProviderError):
    """Raised when a model call exceeds the configured timeout."""


class MalformedOutputError(ProviderError):
    """Raised when a model returns output that fails schema validation."""


class ProviderHealth(BaseModel):
    """Health metadata for the configured AI provider."""

    provider_name: str
    mode: str
    ready: bool
    detail: str | None = None


class ExtractionResult(BaseModel):
    """Structured wrapper returned by AI extraction providers."""

    provider: str
    model_id: str
    data: dict[str, Any] = Field(default_factory=dict)
    raw_text: str | None = None
    warnings: list[str] = Field(default_factory=list)


class AIProvider(ABC):
    """Abstract interface separating extraction logic from model vendors."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Short identifier for this provider (e.g., 'mock', 'gemini')."""

    @abstractmethod
    def health_check(self) -> ProviderHealth:
        """Report whether the provider is configured and ready."""

    @abstractmethod
    def extract_document_fields(
        self, text: str, document_type: str
    ) -> ExtractionResult:
        """Extract structured equipment expectations from document text."""

    @abstractmethod
    def analyze_equipment_image(
        self, image_bytes: bytes, mime_type: str
    ) -> ExtractionResult:
        """Extract observed equipment attributes from a site photograph."""
