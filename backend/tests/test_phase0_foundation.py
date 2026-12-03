"""Phase 0 tests for health endpoint, configuration, and AI provider abstraction."""

import pytest
from fastapi.testclient import TestClient

from app.ai.providers.base import ProviderUnavailableError
from app.ai.providers.factory import get_ai_provider
from app.ai.providers.mock import MockAIProvider
from app.core.config import Settings
from app.main import create_app


def test_health_endpoint_returns_ok() -> None:
    app = create_app()
    client = TestClient(app)

    response = client.get("/health")
    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "SiteSentry"
    assert payload["version"] == "0.1.0"
    assert payload["ai_provider"]["provider_name"] == "mock"
    assert payload["ai_provider"]["ready"] is True


def test_settings_defaults_and_cors_parsing() -> None:
    settings = Settings()
    assert settings.ai_provider == "mock"
    assert settings.max_upload_size_mb == 25
    assert "http://localhost:3000" in settings.cors_origin_list


def test_mock_ai_provider_extracts_without_fabricating() -> None:
    settings = Settings(ai_provider="mock")
    provider = get_ai_provider(settings)
    assert isinstance(provider, MockAIProvider)

    doc_result = provider.extract_document_fields(
        "Purchase Order: PO-001\nModel Number: SWG-480-A\nQuantity: 10 units",
        "purchase_order",
    )
    assert doc_result.provider == "mock"
    assert doc_result.data["items"][0]["model_number"] == "SWG-480-A"

    # Without OCR label text the mock provider must not invent visual attributes.
    img_result = provider.analyze_equipment_image(b"fake-bytes", "image/jpeg")
    assert img_result.provider == "mock"
    assert img_result.data["labels"] == []
    assert any("No OCR label text" in warning for warning in img_result.warnings)


def test_gemini_provider_without_key_raises_unavailable() -> None:
    settings = Settings(ai_provider="gemini", gemini_api_key=None)
    with pytest.raises(ProviderUnavailableError):
        get_ai_provider(settings)
