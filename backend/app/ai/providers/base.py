"""AI provider abstraction, structured extraction outputs, and error types."""

from abc import ABC, abstractmethod
from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.base import ConditionStatus, ConfidenceScore
from app.schemas.domain import ImageRegion


class ProviderError(Exception):
    """Base error for all AI provider failures."""


class ProviderUnavailableError(ProviderError):
    """Raised when an AI provider cannot be reached, is rate-limited, or lacks credentials."""


class ProviderTimeoutError(ProviderError):
    """Raised when a model call exceeds the configured timeout."""


class MalformedOutputError(ProviderError):
    """Raised when a model returns output that fails schema validation."""


class ExtractedDocumentItem(BaseModel):
    """Structured equipment/delivery record extracted from a project document."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    name: str | None = None
    category: str | None = None
    manufacturer: str | None = None
    model_number: str | None = None
    serial_number: str | None = None
    quantity: int | None = Field(default=None, ge=0)
    unit: str | None = None
    destination: str | None = None
    delivery_date: date | None = None
    purchase_order_number: str | None = None
    specifications: dict[str, str | int | float | bool] = Field(default_factory=dict)
    page_number: int | None = Field(default=None, ge=1)
    source_snippet: str | None = None
    field_confidences: dict[str, ConfidenceScore] = Field(default_factory=dict)


class DocumentExtractionOutput(BaseModel):
    """Validated structured payload returned by document extraction providers."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    items: list[ExtractedDocumentItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ObservedLabel(BaseModel):
    """A single equipment or shipping label read from a photograph."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    manufacturer: str | None = None
    model_number: str | None = None
    serial_number: str | None = None
    description: str | None = None
    destination: str | None = None
    region: ImageRegion | None = None
    field_confidences: dict[str, ConfidenceScore] = Field(default_factory=dict)


class VisualAnalysisOutput(BaseModel):
    """Validated structured payload returned by visual analysis providers.

    ``visible_unit_count`` is advisory only: the pipeline never promotes a model's
    visual guess to a verified observation quantity.
    """

    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    labels: list[ObservedLabel] = Field(default_factory=list)
    observed_condition: ConditionStatus = ConditionStatus.UNKNOWN
    damage_indicators: list[str] = Field(default_factory=list)
    visible_unit_count: int | None = Field(default=None, ge=0)
    count_method: str | None = None
    quantity_is_sufficiently_observable: bool = False
    notes: str | None = None
    warnings: list[str] = Field(default_factory=list)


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
        self, image_bytes: bytes, mime_type: str, ocr_text: str | None = None
    ) -> ExtractionResult:
        """Extract observed equipment attributes from a site photograph.

        ``data`` must validate against :class:`VisualAnalysisOutput`; ``ocr_text`` is any
        label text the deterministic OCR stage already produced for the same photograph.
        """