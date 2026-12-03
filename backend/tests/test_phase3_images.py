"""Phase 3 tests for photograph validation, label OCR parsing, visual analysis, and the API."""

import json
from io import BytesIO

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image as PILImage

from app.ai.providers.base import (
    ExtractionResult,
    MalformedOutputError,
    ObservedLabel,
    ProviderUnavailableError,
    VisualAnalysisOutput,
)
from app.ai.providers.gemini import GeminiAIProvider
from app.ai.providers.mock import MockAIProvider
from app.api.images import provide_ocr_backend
from app.core.config import Settings, get_settings
from app.main import create_app
from app.schemas import ConditionStatus, ObservationRole, SourceType
from app.services.documents.ocr import OCRResult
from app.services.images.analyzer import (
    ImageAnalysisResponse,
    ImageIntelligenceService,
    ImageTooLargeError,
)
from app.services.images.label_parser import parse_label_text
from app.services.images.preprocessing import ImageValidationError, prepare_photograph

LABEL_TEXT = (
    "EXAMPLE ELECTRIC SWITCHGEAR\n"
    "MFR: Example Electric\n"
    "MODEL NO: SWG-480-A\n"
    "S/N: SN-SWG-001\n"
    "QTY: 10\n"
    "DESTINATION: Building A, Floor 3\n"
)

MULTI_UNIT_LABEL_TEXT = (
    "MFR: Example Electric\n"
    "MODEL: SWG-480-A\n"
    "S/N: SN-001\n"
    "S/N: SN-002\n"
    "S/N: SN-003\n"
    "QTY: 10\n"
    "DESTINATION: Building A, Floor 3\n"
)


class FakeOCRBackend:
    """Deterministic OCR backend so tests never require a local Tesseract install."""

    def __init__(self, text: str, confidence: float = 0.86) -> None:
        self.text = text
        self.confidence = confidence
        self.calls = 0

    def extract_text(self, image_bytes: bytes) -> OCRResult:
        self.calls += 1
        assert len(image_bytes) > 0
        return OCRResult(text=self.text, confidence=self.confidence)


class QuantityClaimingProvider(MockAIProvider):
    """Adversarial provider that asserts a delivery quantity from pixels alone."""

    def analyze_equipment_image(
        self, image_bytes: bytes, mime_type: str, ocr_text: str | None = None
    ) -> ExtractionResult:
        output = VisualAnalysisOutput(
            labels=[],
            observed_condition=ConditionStatus.INTACT,
            visible_unit_count=10,
            count_method="model_estimate",
            quantity_is_sufficiently_observable=True,
        )
        return ExtractionResult(
            provider="stub",
            model_id="stub-v1",
            data=output.model_dump(mode="json"),
        )


class ConflictingVisionProvider(MockAIProvider):
    """Provider whose vision output disagrees with the deterministic OCR text."""

    def analyze_equipment_image(
        self, image_bytes: bytes, mime_type: str, ocr_text: str | None = None
    ) -> ExtractionResult:
        output = VisualAnalysisOutput(
            labels=[
                ObservedLabel(
                    manufacturer="Other Corp",
                    model_number="SWG-999-Z",
                    serial_number="SN-999",
                )
            ]
        )
        return ExtractionResult(
            provider="stub",
            model_id="stub-v1",
            data=output.model_dump(mode="json"),
        )


def _photo_bytes(size: tuple[int, int] = (1200, 800), fmt: str = "JPEG") -> bytes:
    """Create an in-memory photograph of a uniform surface (no fabricated content)."""
    buffer = BytesIO()
    PILImage.new("RGB", size, color=(200, 200, 200)).save(buffer, format=fmt)
    return buffer.getvalue()


def _analyze(
    *,
    ocr_text: str,
    provider: MockAIProvider | None = None,
    filename: str = "delivery_01.jpg",
    inspection_id: str | None = "insp_demo",
) -> ImageAnalysisResponse:
    service = ImageIntelligenceService(
        ai_provider=provider or MockAIProvider(),
        ocr_backend=FakeOCRBackend(ocr_text),
    )
    return service.analyze_from_bytes(
        file_bytes=_photo_bytes(),
        filename=filename,
        mime_type="image/jpeg",
        project_id="proj_demo",
        inspection_id=inspection_id,
    )


def test_label_parser_extracts_explicit_fields_and_dedupes_serials() -> None:
    parsed = parse_label_text(LABEL_TEXT + "S/N: SN-SWG-001\n")

    assert parsed.manufacturer == "Example Electric"
    assert parsed.model_number == "SWG-480-A"
    assert parsed.serial_numbers == ["SN-SWG-001"]
    assert parsed.label_declared_quantity == 10
    assert parsed.destination == "Building A, Floor 3"
    assert parsed.field_snippets["model_number"].startswith("MODEL NO")
    assert 0.0 < parsed.field_confidences["model_number"] <= 1.0


def test_label_parser_does_not_invent_fields() -> None:
    parsed = parse_label_text("Delivered by truck. Please handle with care.")

    assert parsed.is_empty is True
    assert parsed.manufacturer is None
    assert parsed.model_number is None
    assert parsed.serial_numbers == []
    assert parsed.label_declared_quantity is None
    assert parse_label_text("").is_empty is True


def test_prepare_photograph_rejects_corrupt_tiny_and_empty_uploads() -> None:
    with pytest.raises(ImageValidationError):
        prepare_photograph(b"not-an-image", "image/jpeg")
    with pytest.raises(ImageValidationError):
        prepare_photograph(b"", "image/jpeg")
    with pytest.raises(ImageValidationError):
        prepare_photograph(_photo_bytes(size=(120, 120)), "image/jpeg")
    with pytest.raises(ImageValidationError):
        prepare_photograph(_photo_bytes(fmt="GIF"), "image/gif")


def test_prepare_photograph_downscales_large_images_and_flags_low_resolution() -> None:
    large = prepare_photograph(_photo_bytes(size=(3200, 2400)), "image/jpeg")
    assert large.resized is True
    assert large.low_resolution is False
    with PILImage.open(BytesIO(large.analysis_bytes)) as analysis_image:
        assert max(analysis_image.size) <= 1600

    small = prepare_photograph(_photo_bytes(size=(800, 600)), "image/jpeg")
    assert small.low_resolution is True
    assert small.resized is False
    assert any("low" in warning.lower() for warning in small.warnings)

    mismatched = prepare_photograph(_photo_bytes(fmt="PNG"), "image/jpeg")
    assert mismatched.source_mime_type == "image/png"
    assert any("does not match" in warning for warning in mismatched.warnings)


def test_photograph_analysis_returns_ordered_serials_and_image_evidence() -> None:
    result = _analyze(ocr_text=MULTI_UNIT_LABEL_TEXT)
    observation = result.observation

    assert observation.observation_role == ObservationRole.PHYSICAL_OBSERVATION
    assert observation.source_type == SourceType.PHOTOGRAPH
    assert observation.source_id == result.image.image_id
    assert observation.equipment.quantity == 3
    assert observation.quantity_is_sufficiently_observable is True
    assert observation.equipment.serial_number == "SN-001"
    assert observation.equipment.model_number == "SWG-480-A"
    assert observation.equipment.destination == "Building A, Floor 3"
    assert observation.equipment.specifications["label_declared_quantity"] == 10
    assert (
        observation.equipment.specifications["observed_unit_count_method"]
        == "distinct_serial_numbers"
    )

    attributes = {item.attribute_name for item in observation.evidence}
    assert {"manufacturer", "model_number", "serial_number", "quantity", "equipment_label"} <= (
        attributes
    )
    for item in observation.evidence:
        assert item.source_type == SourceType.PHOTOGRAPH
        assert item.page_number is None

    assert result.label_text is not None and "SWG-480-A" in result.label_text
    assert result.preprocessing.ocr_used is True
    assert result.preprocessing.ocr_confidence == pytest.approx(0.86)
    assert result.image.width_px == 1200
    assert len(result.image.sha256) == 64


def test_single_serial_does_not_verify_delivery_quantity() -> None:
    result = _analyze(ocr_text=LABEL_TEXT)
    observation = result.observation

    assert observation.equipment.quantity == 1
    assert observation.quantity_is_sufficiently_observable is False
    assert observation.equipment.specifications["label_declared_quantity"] == 10
    assert any("does not establish" in warning for warning in observation.warnings)


def test_vision_quantity_estimate_is_advisory_not_verified() -> None:
    result = _analyze(ocr_text="", provider=QuantityClaimingProvider())
    observation = result.observation

    assert observation.equipment.quantity is None
    assert observation.quantity_is_sufficiently_observable is False
    assert observation.equipment.specifications["vision_estimated_visible_units"] == 10
    assert observation.observed_condition == ConditionStatus.INTACT
    assert any("not accepted" in warning for warning in observation.warnings)


def test_ocr_label_text_wins_over_conflicting_vision_output() -> None:
    result = _analyze(ocr_text=LABEL_TEXT, provider=ConflictingVisionProvider())
    observation = result.observation

    assert observation.equipment.manufacturer == "Example Electric"
    assert observation.equipment.model_number == "SWG-480-A"
    assert observation.equipment.serial_number == "SN-SWG-001"
    assert any("disagree" in warning for warning in result.warnings)


def test_unreadable_photograph_reports_no_label_without_fabricating_fields() -> None:
    result = _analyze(ocr_text="")
    observation = result.observation

    assert observation.equipment.manufacturer is None
    assert observation.equipment.model_number is None
    assert observation.equipment.serial_number is None
    assert observation.equipment.quantity is None
    assert observation.quantity_is_sufficiently_observable is False
    assert observation.observed_condition == ConditionStatus.UNKNOWN
    assert len(observation.evidence) == 1
    assert observation.evidence[0].extracted_text is None
    assert any("No readable equipment label" in warning for warning in observation.warnings)


def test_photograph_size_limit_enforced() -> None:
    service = ImageIntelligenceService(ai_provider=MockAIProvider(), max_upload_size_mb=1)
    with pytest.raises(ImageTooLargeError):
        service.analyze_from_bytes(
            file_bytes=b"x" * (1024 * 1024 + 1),
            filename="huge.jpg",
            mime_type="image/jpeg",
            project_id="proj_demo",
        )


def test_gemini_visual_analysis_validates_structured_output() -> None:
    valid_payload = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": json.dumps(
                                {
                                    "labels": [
                                        {
                                            "manufacturer": "Example Electric",
                                            "model_number": "SWG-480-A",
                                            "serial_number": "SN-001",
                                            "region": {
                                                "x": 0.1,
                                                "y": 0.2,
                                                "width": 0.3,
                                                "height": 0.2,
                                            },
                                            "field_confidences": {"model_number": 0.93},
                                        }
                                    ],
                                    "observed_condition": "intact",
                                    "visible_unit_count": 1,
                                    "quantity_is_sufficiently_observable": False,
                                    "warnings": ["Label partially shadowed."],
                                }
                            )
                        }
                    ]
                }
            }
        ]
    }
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=valid_payload))
    )
    provider = GeminiAIProvider(api_key="test-key", http_client=client)
    result = provider.analyze_equipment_image(_photo_bytes(), "image/jpeg", "MODEL: SWG-480-A")

    assert result.provider == "gemini"
    assert result.data["labels"][0]["model_number"] == "SWG-480-A"
    assert result.data["labels"][0]["region"]["width"] == 0.3
    assert result.warnings == ["Label partially shadowed."]

    out_of_bounds_payload = json.loads(valid_payload["candidates"][0]["content"]["parts"][0]["text"])
    out_of_bounds_payload["labels"][0]["region"] = {
        "x": 0.9,
        "y": 0.2,
        "width": 0.5,
        "height": 0.2,
    }
    bad_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                200,
                json={
                    "candidates": [
                        {"content": {"parts": [{"text": json.dumps(out_of_bounds_payload)}]}}
                    ]
                },
            )
        )
    )
    with pytest.raises(MalformedOutputError):
        GeminiAIProvider(api_key="test-key", http_client=bad_client).analyze_equipment_image(
            _photo_bytes(), "image/jpeg"
        )

    with pytest.raises(ProviderUnavailableError):
        GeminiAIProvider(api_key=None).analyze_equipment_image(_photo_bytes(), "image/jpeg")


def test_api_analyze_endpoint_end_to_end() -> None:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: Settings(ai_provider="mock")
    app.dependency_overrides[provide_ocr_backend] = lambda: FakeOCRBackend(LABEL_TEXT)
    client = TestClient(app)

    try:
        response = client.post(
            "/api/images/analyze",
            data={
                "project_id": "proj_demo",
                "inspection_id": "insp_demo",
                "location_hint": "Loading dock 2",
            },
            files={"file": ("delivery.jpg", _photo_bytes(), "image/jpeg")},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["image"]["project_id"] == "proj_demo"
        assert body["image"]["analysis_status"] == "processed"
        assert body["image"]["location_hint"] == "Loading dock 2"
        assert body["observation"]["equipment"]["model_number"] == "SWG-480-A"
        assert body["observation"]["equipment"]["quantity"] == 1
        assert body["observation"]["evidence"][-1]["source_type"] == "photograph"
        assert body["preprocessing"]["width_px"] == 1200

        unsupported = client.post(
            "/api/images/analyze",
            data={"project_id": "proj_demo"},
            files={"file": ("notes.txt", b"plain text", "text/plain")},
        )
        assert unsupported.status_code == 415

        corrupt = client.post(
            "/api/images/analyze",
            data={"project_id": "proj_demo"},
            files={"file": ("broken.jpg", b"not-an-image", "image/jpeg")},
        )
        assert corrupt.status_code == 400
    finally:
        app.dependency_overrides.clear()
