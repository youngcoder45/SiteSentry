"""Deterministic parsing of OCR text read from equipment, carton, and shipping labels.

The parser extracts only values explicitly printed on the label. It never infers a
manufacturer, model, serial number, or quantity from surrounding context, and it
returns ``None`` for anything the OCR text does not state.
"""

import re

from pydantic import Field

from app.schemas import SiteSentryModel

EXPLICIT_FIELD_CONFIDENCE = 0.90
IMPLIED_QUANTITY_CONFIDENCE = 0.75
MAX_FIELD_LENGTH = 120

MANUFACTURER_RE = re.compile(
    r"(?:manufacturer|mfr\.?|maker|vendor)\s*[:.#]?\s*([^\n]{1,80})",
    re.IGNORECASE,
)
MODEL_RE = re.compile(
    r"(?:model(?:\s*(?:no\.?|number|#))?|part\s*(?:no\.?|number|#)|p/n)"
    r"\s*[:.#]?\s*([A-Za-z0-9][A-Za-z0-9._/\-]{1,39})",
    re.IGNORECASE,
)
SERIAL_RE = re.compile(
    r"(?:serial(?:\s*(?:no\.?|number|#))?|s/n|sn\s*#?)"
    r"\s*[:.#]?\s*([A-Za-z0-9][A-Za-z0-9._\-]{2,39})",
    re.IGNORECASE,
)
QUANTITY_KEY_RE = re.compile(
    r"(?:\bqty\b|\bquantity\b)\s*[:.#]?\s*(\d{1,5})\b",
    re.IGNORECASE,
)
QUANTITY_IMPLIED_RE = re.compile(
    r"\b(\d{1,5})\s*(?:units?|pcs|pieces|nos\.?)\b",
    re.IGNORECASE,
)
DESTINATION_RE = re.compile(
    r"(?:destination|deliver(?:y)?\s*to|ship\s*to|location)\s*[:.#]?\s*([^\n]{2,120})",
    re.IGNORECASE,
)

# Stops a free-text value where the next label key begins on the same OCR line,
# e.g. "Example Electric Model No: SWG-480-A".
NEXT_KEY_RE = re.compile(
    r"\s+(?=(?:model|mfr\.?|manufacturer|serial|s/n|sn|qty|quantity|destination"
    r"|deliver(?:y)?\s*to|ship\s*to|location)\b)",
    re.IGNORECASE,
)


def _clean_value(raw: str) -> str | None:
    """Trim a captured value to its own field, removing OCR punctuation noise."""
    value = NEXT_KEY_RE.split(raw, maxsplit=1)[0]
    value = value.strip(" \t:.,;|#-")
    if not value:
        return None
    return value[:MAX_FIELD_LENGTH]


class ParsedLabel(SiteSentryModel):
    """Fields explicitly readable from label OCR text."""

    manufacturer: str | None = Field(default=None, max_length=MAX_FIELD_LENGTH)
    model_number: str | None = Field(default=None, max_length=MAX_FIELD_LENGTH)
    serial_numbers: list[str] = Field(default_factory=list)
    label_declared_quantity: int | None = Field(default=None, ge=0)
    destination: str | None = Field(default=None, max_length=MAX_FIELD_LENGTH)
    field_snippets: dict[str, str] = Field(default_factory=dict)
    field_confidences: dict[str, float] = Field(default_factory=dict)

    @property
    def is_empty(self) -> bool:
        """Whether no label field could be read at all."""
        return not any(
            (
                self.manufacturer,
                self.model_number,
                self.serial_numbers,
                self.label_declared_quantity is not None,
                self.destination,
            )
        )


def _dedupe_case_insensitive(values: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for value in values:
        key = value.casefold()
        if key in seen:
            continue
        seen.add(key)
        unique.append(value)
    return unique


def parse_label_text(text: str) -> ParsedLabel:
    """Extract explicitly printed label fields from OCR text deterministically."""
    if not text or not text.strip():
        return ParsedLabel()

    field_snippets: dict[str, str] = {}
    field_confidences: dict[str, float] = {}

    manufacturer_match = MANUFACTURER_RE.search(text)
    manufacturer = _clean_value(manufacturer_match.group(1)) if manufacturer_match else None
    if manufacturer:
        field_snippets["manufacturer"] = manufacturer_match.group(0).strip()[:200]
        field_confidences["manufacturer"] = EXPLICIT_FIELD_CONFIDENCE

    model_match = MODEL_RE.search(text)
    model_number = _clean_value(model_match.group(1)) if model_match else None
    if model_number:
        field_snippets["model_number"] = model_match.group(0).strip()[:200]
        field_confidences["model_number"] = EXPLICIT_FIELD_CONFIDENCE

    serial_matches = SERIAL_RE.finditer(text)
    serial_numbers: list[str] = []
    serial_snippet: str | None = None
    for match in serial_matches:
        value = _clean_value(match.group(1))
        if not value:
            continue
        serial_numbers.append(value)
        serial_snippet = serial_snippet or match.group(0).strip()[:200]
    serial_numbers = _dedupe_case_insensitive(serial_numbers)
    if serial_numbers:
        field_snippets["serial_number"] = serial_snippet or serial_numbers[0]
        field_confidences["serial_number"] = EXPLICIT_FIELD_CONFIDENCE

    quantity: int | None = None
    quantity_match = QUANTITY_KEY_RE.search(text)
    if quantity_match:
        quantity = int(quantity_match.group(1))
        field_snippets["quantity"] = quantity_match.group(0).strip()[:200]
        field_confidences["quantity"] = EXPLICIT_FIELD_CONFIDENCE
    else:
        implied_match = QUANTITY_IMPLIED_RE.search(text)
        if implied_match:
            quantity = int(implied_match.group(1))
            field_snippets["quantity"] = implied_match.group(0).strip()[:200]
            field_confidences["quantity"] = IMPLIED_QUANTITY_CONFIDENCE

    destination_match = DESTINATION_RE.search(text)
    destination = _clean_value(destination_match.group(1)) if destination_match else None
    if destination:
        field_snippets["destination"] = destination_match.group(0).strip()[:200]
        field_confidences["destination"] = EXPLICIT_FIELD_CONFIDENCE

    return ParsedLabel(
        manufacturer=manufacturer,
        model_number=model_number,
        serial_numbers=serial_numbers,
        label_declared_quantity=quantity,
        destination=destination,
        field_snippets=field_snippets,
        field_confidences=field_confidences,
    )
