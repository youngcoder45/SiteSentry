"""Gemini multimodal provider using structured JSON output validation."""

import base64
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
    VisualAnalysisOutput,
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

VISUAL_ANALYSIS_PROMPT = """You are a construction site visual verification engine for SiteSentry.
You are shown one photograph taken at a construction site, usually of delivered equipment,
its packaging, or its rating/serial label.

STRICT RULES:
1. Report ONLY attributes legible in the image. If a label is blurred, cropped, glared, or
   otherwise unreadable, return null for that attribute. Never guess or "correct" a value.
2. One entry in "labels" per distinct physical label you can read. Do not merge labels.
3. Do NOT claim how many units were delivered. Set "visible_unit_count" only when you can
   actually count distinct units in frame, and set "quantity_is_sufficiently_observable" to
   true only when the image clearly shows the full set being counted.
4. "region" is a normalized bounding box (x, y, width, height in 0..1) for the label, and only
   when you are confident of its location.
5. Report damage only when visible: crushed packaging, water damage, exposed internals, broken
   parts. Otherwise use "intact" only if packaging is clearly undamaged, else "unknown".
6. Do not identify people, faces, license plates, or other personal data.
7. Return ONLY valid JSON matching this schema:
{{
  "labels": [
    {{
      "manufacturer": string | null,
      "model_number": string | null,
      "serial_number": string | null,
      "description": string | null,
      "destination": string | null,
      "region": {{"x": number, "y": number, "width": number, "height": number,
                  "label": string | null}} | null,
      "field_confidences": {{"field_name": number_between_0_and_1}}
    }}
  ],
  "observed_condition": "unknown" | "intact" | "damaged_packaging" |
                        "damaged_equipment" | "unreadable_label",
  "damage_indicators": [string],
  "visible_unit_count": integer | null,
  "count_method": string | null,
  "quantity_is_sufficiently_observable": boolean,
  "notes": string | null,
  "warnings": [string]
}}

OCR TEXT ALREADY EXTRACTED FROM THIS PHOTOGRAPH (may be empty or contain OCR errors;
treat it as supporting evidence, not as ground truth):
{ocr_text}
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

    def _generate_structured_json(self, parts: list[dict[str, Any]]) -> str:
        """POST to generateContent and return the raw JSON text of the first candidate."""
        if not self._api_key:
            raise ProviderUnavailableError("GEMINI_API_KEY is required when AI_PROVIDER=gemini.")

        url = f"{GEMINI_API_BASE}/{self._model}:generateContent"
        payload: dict[str, Any] = {
            "contents": [{"parts": parts}],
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
                f"Gemini request timed out after {self._timeout_seconds}s."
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
            return body["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise MalformedOutputError(
                f"Gemini response missing structured content: {type(exc).__name__}"
            ) from exc

    def extract_document_fields(self, text: str, document_type: str) -> ExtractionResult:
        """Call Gemini generateContent and validate structured JSON output."""
        if not self._api_key:
            raise ProviderUnavailableError("GEMINI_API_KEY is required when AI_PROVIDER=gemini.")
        if not text.strip():
            warning = f"No text available to extract from {document_type}."
            return ExtractionResult(
                provider=self.name,
                model_id=self._model,
                data=DocumentExtractionOutput(items=[], warnings=[warning]).model_dump(
                    mode="json"
                ),
                raw_text=text,
                warnings=[warning],
            )

        prompt = DOCUMENT_EXTRACTION_PROMPT.format(document_type=document_type, text=text)
        raw_json_text = self._generate_structured_json([{"text": prompt}])

        try:
            validated = DocumentExtractionOutput.model_validate(json.loads(raw_json_text))
        except (json.JSONDecodeError, ValidationError) as exc:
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
        self, image_bytes: bytes, mime_type: str, ocr_text: str | None = None
    ) -> ExtractionResult:
        """Analyze a site photograph and validate the structured visual output."""
        if not self._api_key:
            raise ProviderUnavailableError("GEMINI_API_KEY is required when AI_PROVIDER=gemini.")
        if not image_bytes:
            raise ValueError("Photograph bytes are empty; visual analysis was skipped.")

        prompt = VISUAL_ANALYSIS_PROMPT.format(
            ocr_text=(ocr_text.strip() if ocr_text and ocr_text.strip() else "(none)")
        )
        parts = [
            {"text": prompt},
            {
                "inline_data": {
                    "mime_type": mime_type,
                    "data": base64.b64encode(image_bytes).decode("ascii"),
                }
            },
        ]
        raw_json_text = self._generate_structured_json(parts)

        try:
            validated = VisualAnalysisOutput.model_validate(json.loads(raw_json_text))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise MalformedOutputError(
                f"Gemini returned invalid visual analysis output: {type(exc).__name__}"
            ) from exc

        return ExtractionResult(
            provider=self.name,
            model_id=self._model,
            data=validated.model_dump(mode="json"),
            raw_text=raw_json_text,
            warnings=validated.warnings,
        )
