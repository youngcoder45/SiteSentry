"""Gemini multimodal provider using structured JSON output validation."""

import json
from typing import Any

import httpx
from pydantic import ValidationError

from app.ai.providers.base import (
    AIProvider,
    DocumentExtractionOutput,
    ExtractionResult,
    MalformedOutputError,
    ProviderHealth,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

DOCUMENT_EXTRACTION_PROMPT = """You are a construction document extraction engine for SiteSentry.
Extract structured equipment and delivery records from the provided {document_type} text.
Pages are marked with [Page N].

STRICT RULES:
1. NEVER fabricate or guess missing values. Return null for any field not explicitly stated.
2. Preserve exact model numbers, manufacturer names, quantities, units, destinations, and PO numbers.
3. Attach the exact page_number and verbatim source_snippet supporting each extracted item.
4. Return ONLY valid JSON matching this schema:
{{
  "items": [
    {{
      "name": string | null,
      "category": string | null,
      "manufacturer": string | null,
      "model_number": string | null,
      "serial_number": string | null,
      "quantity": integer | null,
      "unit": string | null,
      "destination": string | null,
      "delivery_date": "YYYY-MM-DD" | null,
      "purchase_order_number": string | null,
      "specifications": {{}},
      "page_number": integer | null,
      "source_snippet": string | null,
      "field_confidences": {{"field_name": number_between_0_and_1}}
    }}
  ],
  "warnings": [string]
}}

DOCUMENT TEXT:
{text}
"""


class GeminiAIProvider(AIProvider):
    """Production Gemini provider configured via environment variables."""

    def __init__(
        self,
        api_key: str | None,
        model: str = "gemini-2.5-flash",
        timeout_seconds: int = 30,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._http_client = http_client

    @property
    def name(self) -> str:
        return "gemini"

    def health_check(self) -> ProviderHealth:
        if not self._api_key:
            return ProviderHealth(
                provider_name=self.name,
                mode="cloud-api",
                ready=False,
                detail="GEMINI_API_KEY is not configured.",
            )
        return ProviderHealth(
            provider_name=self.name,
            mode="cloud-api",
            ready=True,
            detail=f"Configured with model {self._model}.",
        )

    def extract_document_fields(
        self, text: str, document_type: str
    ) -> ExtractionResult:
        """Call Gemini generateContent and validate structured JSON output."""
        if not self._api_key:
            raise ProviderUnavailableError("GEMINI_API_KEY is required when AI_PROVIDER=gemini.")
        if not text.strip():
            return ExtractionResult(
                provider=self.name,
                model_id=self._model,
                data=DocumentExtractionOutput(
                    items=[],
                    warnings=[f"No text available to extract from {document_type}."],
                ).model_dump(mode="json"),
                raw_text=text,
                warnings=[f"No text available to extract from {document_type}."],
            )

        url = f"{GEMINI_API_BASE}/{self._model}:generateContent"
        prompt = DOCUMENT_EXTRACTION_PROMPT.format(document_type=document_type, text=text)
        payload: dict[str, Any] = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
            },
        }

        try:
            if self._http_client is not None:
                response = self._http_client.post(
                    url,
                    params={"key": self._api_key},
                    json=payload,
                    timeout=self._timeout_seconds,
                )
            else:
                with httpx.Client(timeout=self._timeout_seconds) as client:
                    response = client.post(
                        url,
                        params={"key": self._api_key},
                        json=payload,
                    )
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                f"Gemini extraction timed out after {self._timeout_seconds}s."
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(f"Gemini HTTP error: {type(exc).__name__}") from exc

        if response.status_code == 429:
            raise ProviderUnavailableError("Gemini API rate limit exceeded (HTTP 429).")
        if response.status_code >= 500:
            raise ProviderUnavailableError(
                f"Gemini API service unavailable (HTTP {response.status_code})."
            )
        if response.status_code >= 400:
            raise ProviderUnavailableError(
                f"Gemini API rejected request (HTTP {response.status_code})."
            )

        try:
            body = response.json()
            raw_json_text = body["candidates"][0]["content"]["parts"][0]["text"]
            parsed_json = json.loads(raw_json_text)
            validated = DocumentExtractionOutput.model_validate(parsed_json)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError, ValidationError) as exc:
            raise MalformedOutputError(
                f"Gemini returned invalid structured extraction output: {type(exc).__name__}"
            ) from exc

        return ExtractionResult(
            provider=self.name,
            model_id=self._model,
            data=validated.model_dump(mode="json"),
            raw_text=raw_json_text,
            warnings=validated.warnings,
        )

    def analyze_equipment_image(
        self, image_bytes: bytes, mime_type: str
    ) -> ExtractionResult:
        """Visual analysis via Gemini is scheduled for Phase 3."""
        raise ProviderUnavailableError(
            "Gemini visual analysis is scheduled for Phase 3 implementation."
        )
