"""Phase 2 tests for PDF ingestion, OCR fallback, structured extraction, and /api/documents/extract."""

import json
from datetime import date
from io import BytesIO

import fitz
import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image as PILImage

from app.ai.providers.base import (
    MalformedOutputError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from app.ai.providers.gemini import GeminiAIProvider
from app.ai.providers.mock import MockAIProvider
from app.main import create_app
from app.schemas import ObservationRole, SourceType
from app.services.documents.extractor import DocumentIntelligenceService, DocumentTooLargeError
from app.services.documents.ocr import OCRResult, TesseractOCRBackend


def _build_pdf(pages: list[str]) -> bytes:
    """Create a multi-page native-text PDF in memory using PyMuPDF."""
    doc = fitz.open()
    try:
        for body in pages:
            page = doc.new_page()
            page.insert_text((72, 72), body, fontsize=11)
        return doc.tobytes()
    finally:
        doc.close()


def _build_mixed_scanned_pdf(page1_text: str) -> bytes:
    """Create a 2-page PDF: page 1 native text, page 2 pure raster image (no text layer)."""
    doc = fitz.open()
    try:
        p1 = doc.new_page()
        p1.insert_text((72, 72), page1_text, fontsize=11)

        p2 = doc.new_page()
        img = PILImage.new("RGB", (400, 200), color=(240, 240, 240))
        buf = BytesIO()
        img.save(buf, format="PNG")
        p2.insert_image(fitz.Rect(50, 50, 350, 250), stream=buf.getvalue())
        return doc.tobytes()
    finally:
        doc.close()


class FakeOCRBackend:
    """Deterministic OCR backend for verifying scanned-page fallback."""

    def __init__(self, text: str, confidence: float = 0.82) -> None:
        self.text = text
        self.confidence = confidence
        self.calls = 0

    def extract_text(self, image_bytes: bytes) -> OCRResult:
        self.calls += 1
        assert len(image_bytes) > 0
        return OCRResult(text=self.text, confidence=self.confidence)


def test_multipage_purchase_order_extraction_retains_page_references() -> None:
    pdf_bytes = _build_pdf(
        [
            (
                "PURCHASE ORDER\n"
                "Purchase Order: PO-001\n"
                "Required Delivery Date: 2026-12-10\n"
                "Destination: Building A, Floor 3\n"
                "Equipment Name: Electrical Switchgear\n"
                "Manufacturer: Example Electric\n"
                "Model Number: SWG-480-A\n"
                "Quantity: 10 units\n"
            ),
            (
                "Equipment Name: Step-Down Transformer\n"
                "Manufacturer: Example Electric\n"
                "Model Number: TRN-1500-B\n"
                "Serial Number: SN-TRN-009\n"
                "Quantity: 2 units\n"
            ),
        ]
    )

    service = DocumentIntelligenceService(ai_provider=MockAIProvider())
    result = service.extract_from_bytes(
        file_bytes=pdf_bytes,
        filename="PO-001.pdf",
        mime_type="application/pdf",
        source_type=SourceType.PURCHASE_ORDER,
        project_id="proj_dc1",
    )

    assert result.document.page_count == 2
    assert len(result.observations) == 2

    obs1, obs2 = result.observations
    assert obs1.observation_role == ObservationRole.EXPECTED_RECORD
    assert obs1.equipment.manufacturer == "Example Electric"
    assert obs1.equipment.model_number == "SWG-480-A"
    assert obs1.equipment.quantity == 10
    assert obs1.equipment.unit == "units"
    assert obs1.equipment.destination == "Building A, Floor 3"
    assert obs1.equipment.purchase_order_ref == "PO-001"
    assert obs1.equipment.expected_delivery_date == date(2026, 12, 10)
    assert obs1.evidence[0].page_number == 1

    assert obs2.equipment.model_number == "TRN-1500-B"
    assert obs2.equipment.serial_number == "SN-TRN-009"
    assert obs2.equipment.quantity == 2
    assert obs2.equipment.purchase_order_ref == "PO-001"
    assert obs2.evidence[0].page_number == 2


def test_delivery_challan_and_specification_extraction() -> None:
    challan_pdf = _build_pdf(
        [
            (
                "DELIVERY CHALLAN\n"
                "PO Number: PO-001\n"
                "Manufacturer: Example Electric\n"
                "Model: SWG-480-A\n"
                "Qty: 9 units\n"
                "Deliver To: Building A, Floor 3\n"
                "Delivery Date: 2026-12-09\n"
            )
        ]
    )
    spec_pdf = _build_pdf(
        [
            (
                "EQUIPMENT SPECIFICATION\n"
                "Equipment: Low-Voltage Switchgear\n"
                "Manufacturer: Example Electric\n"
                "Model Number: SWG-480-A\n"
                "Voltage Rating: 480V 3-Phase\n"
                "Amperage Rating: 1600A\n"
                "Enclosure Rating: NEMA 1\n"
            )
        ]
    )

    service = DocumentIntelligenceService(ai_provider=MockAIProvider())
    challan_res = service.extract_from_bytes(
        file_bytes=challan_pdf,
        filename="challan.pdf",
        mime_type="application/pdf",
        source_type=SourceType.DELIVERY_CHALLAN,
        project_id="proj_dc1",
    )
    assert challan_res.observations[0].observation_role == ObservationRole.DELIVERY_RECORD
    assert challan_res.observations[0].equipment.quantity == 9

    spec_res = service.extract_from_bytes(
        file_bytes=spec_pdf,
        filename="spec.pdf",
        mime_type="application/pdf",
        source_type=SourceType.SPECIFICATION,
        project_id="proj_dc1",
    )
    spec_eq = spec_res.observations[0].equipment
    assert spec_res.observations[0].observation_role == ObservationRole.EXPECTED_RECORD
    assert spec_eq.specifications["voltage_rating"] == "480V 3-Phase"
    assert spec_eq.specifications["amperage_rating"] == "1600A"
    assert spec_eq.specifications["enclosure_rating"] == "NEMA 1"
    assert spec_eq.quantity is None


def test_scanned_pdf_triggers_ocr_fallback_only_on_scanned_pages() -> None:
    pdf_bytes = _build_mixed_scanned_pdf(
        "Purchase Order: PO-002\nManufacturer: Example Electric\nModel Number: SWG-480-A\nQuantity: 5 units"
    )
    fake_ocr = FakeOCRBackend(
        text="Manufacturer: Example Electric\nModel Number: PANEL-240\nQuantity: 4 units",
        confidence=0.78,
    )
    service = DocumentIntelligenceService(
        ai_provider=MockAIProvider(),
        ocr_backend=fake_ocr,
    )

    res = service.extract_from_bytes(
        file_bytes=pdf_bytes,
        filename="mixed_scan.pdf",
        mime_type="application/pdf",
        source_type=SourceType.PURCHASE_ORDER,
        project_id="proj_dc1",
    )

    assert fake_ocr.calls == 1
    assert res.pages[0].used_ocr is False
    assert res.pages[1].used_ocr is True
    assert res.pages[1].ocr_confidence == pytest.approx(0.78)
    assert len(res.observations) == 2
    assert res.observations[1].equipment.model_number == "PANEL-240"
    assert res.observations[1].evidence[0].page_number == 2
    assert res.observations[1].evidence[0].notes == "OCR fallback used on this page."
    assert res.observations[1].field_confidences["model_number"] <= 0.78


def test_tesseract_missing_binary_reports_explicit_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.services.documents.ocr.shutil.which", lambda _: None)
    backend = TesseractOCRBackend()
    result = backend.extract_text(b"not-called-bytes")
    assert result.text == ""
    assert result.confidence is None
    assert any("not installed" in w for w in result.warnings)


def test_document_size_limit_enforced() -> None:
    service = DocumentIntelligenceService(ai_provider=MockAIProvider(), max_upload_size_mb=1)
    with pytest.raises(DocumentTooLargeError):
        service.extract_from_bytes(
            file_bytes=b"x" * (1024 * 1024 + 1),
            filename="huge.txt",
            mime_type="text/plain",
            source_type=SourceType.PURCHASE_ORDER,
            project_id="proj_dc1",
        )


def test_gemini_provider_structured_extraction_and_error_handling() -> None:
    valid_payload = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": json.dumps(
                                {
                                    "items": [
                                        {
                                            "manufacturer": "Example Electric",
                                            "model_number": "SWG-480-A",
                                            "quantity": 10,
                                            "unit": "units",
                                            "destination": "Building A, Floor 3",
                                            "purchase_order_number": "PO-001",
                                            "page_number": 1,
                                            "source_snippet": "PO-001 SWG-480-A Qty 10",
                                            "field_confidences": {"quantity": 0.97},
                                        }
                                    ],
                                    "warnings": [],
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
    res = provider.extract_document_fields("[Page 1]\nPO-001", "purchase_order")
    assert res.provider == "gemini"
    assert res.data["items"][0]["model_number"] == "SWG-480-A"

    # Malformed JSON triggers MalformedOutputError
    bad_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                200, json={"candidates": [{"content": {"parts": [{"text": "{bad-json"}]}}]}
            )
        )
    )
    with pytest.raises(MalformedOutputError):
        GeminiAIProvider(api_key="test-key", http_client=bad_client).extract_document_fields(
            "PO-001", "purchase_order"
        )

    # HTTP 429 rate limit triggers ProviderUnavailableError
    rate_limit_client = httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(429, json={"error": "rate_limit"}))
    )
    with pytest.raises(ProviderUnavailableError):
        GeminiAIProvider(api_key="test-key", http_client=rate_limit_client).extract_document_fields(
            "PO-001", "purchase_order"
        )

    # Timeout triggers ProviderTimeoutError
    def raise_timeout(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    timeout_client = httpx.Client(transport=httpx.MockTransport(raise_timeout))
    with pytest.raises(ProviderTimeoutError):
        GeminiAIProvider(api_key="test-key", http_client=timeout_client).extract_document_fields(
            "PO-001", "purchase_order"
        )


def test_api_upload_sample_purchase_order_pdf() -> None:
    app = create_app()
    client = TestClient(app)

    pdf_bytes = _build_pdf(
        [
            (
                "Purchase Order: PO-001\n"
                "Manufacturer: Example Electric\n"
                "Model Number: SWG-480-A\n"
                "Quantity: 10 units\n"
                "Destination: Building A, Floor 3\n"
                "Required Delivery Date: 2026-12-10\n"
            )
        ]
    )

    resp = client.post(
        "/api/documents/extract",
        data={"source_type": "purchase_order", "project_id": "proj_demo"},
        files={"file": ("PO-001.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["document"]["source_type"] == "purchase_order"
    assert body["document"]["page_count"] == 1
    assert len(body["observations"]) == 1
    obs = body["observations"][0]
    assert obs["equipment"]["model_number"] == "SWG-480-A"
    assert obs["equipment"]["quantity"] == 10
    assert obs["evidence"][0]["page_number"] == 1

    # Unsupported file type rejected
    bad_type = client.post(
        "/api/documents/extract",
        data={"source_type": "purchase_order"},
        files={"file": ("script.exe", b"MZ...", "application/x-msdownload")},
    )
    assert bad_type.status_code == 415

    # Corrupted PDF rejected cleanly
    corrupt = client.post(
        "/api/documents/extract",
        data={"source_type": "purchase_order"},
        files={"file": ("broken.pdf", b"not-a-pdf", "application/pdf")},
    )
    assert corrupt.status_code == 400

    # Photograph source_type rejected on document endpoint
    wrong_source = client.post(
        "/api/documents/extract",
        data={"source_type": "photograph"},
        files={"file": ("po.pdf", pdf_bytes, "application/pdf")},
    )
    assert wrong_source.status_code == 422
