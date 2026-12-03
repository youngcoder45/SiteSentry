"""Deterministic key-value and page-aware parser for construction documents."""

import re
from datetime import date, datetime

from app.ai.providers.base import DocumentExtractionOutput, ExtractedDocumentItem

PAGE_BLOCK_RE = re.compile(r"(?:^|\n)\[Page\s+(\d+)\]\n", re.IGNORECASE)
PO_NUMBER_RE = re.compile(
    r"(?:purchase\s*order(?:\s*(?:no\.?|number|#))?|po\s*(?:no\.?|number|#)?)\s*[:\-]\s*([A-Za-z0-9_-]+)",
    re.IGNORECASE,
)
MANUFACTURER_RE = re.compile(
    r"(?:manufacturer|vendor|make|oem)\s*[:\-]\s*(.+)",
    re.IGNORECASE,
)
MODEL_RE = re.compile(
    r"(?:model(?:\s*(?:no\.?|number))?|part\s*(?:no\.?|number))\s*[:\-]\s*([A-Za-z0-9._-]+)",
    re.IGNORECASE,
)
SERIAL_RE = re.compile(
    r"(?:serial(?:\s*(?:no\.?|number))?|s/n)\s*[:\-]\s*([A-Za-z0-9._-]+)",
    re.IGNORECASE,
)
QUANTITY_RE = re.compile(
    r"(?:quantity|qty)\s*[:\-]\s*(\d+)(?:\s+([A-Za-z]+))?",
    re.IGNORECASE,
)
UNIT_RE = re.compile(r"(?:unit|uom)\s*[:\-]\s*([A-Za-z]+)", re.IGNORECASE)
DESTINATION_RE = re.compile(
    r"(?:destination|deliver(?:y)?\s*to|location|site\s*allocation)\s*[:\-]\s*(.+)",
    re.IGNORECASE,
)
DELIVERY_DATE_RE = re.compile(
    r"(?:required\s*delivery\s*date|delivery\s*date|challan\s*date|due\s*date)\s*[:\-]\s*(.+)",
    re.IGNORECASE,
)
EQUIPMENT_NAME_RE = re.compile(
    r"(?:equipment(?:\s*name)?|item(?:\s*description)?|description|product)\s*[:\-]\s*(.+)",
    re.IGNORECASE,
)
CATEGORY_RE = re.compile(r"(?:category|equipment\s*type)\s*[:\-]\s*(.+)", re.IGNORECASE)
SPEC_VOLTAGE_RE = re.compile(r"(?:voltage(?:\s*rating)?)\s*[:\-]\s*(.+)", re.IGNORECASE)
SPEC_AMPERAGE_RE = re.compile(
    r"(?:amperage(?:\s*rating)?|current\s*rating)\s*[:\-]\s*(.+)", re.IGNORECASE
)
SPEC_ENCLOSURE_RE = re.compile(r"(?:enclosure(?:\s*rating)?|ip\s*rating|nema)\s*[:\-]\s*(.+)", re.IGNORECASE)


def _parse_date_string(raw: str) -> date | None:
    """Parse common ISO or human date strings without guessing years."""
    cleaned = raw.strip().rstrip(".")
    formats = ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d-%m-%Y", "%m/%d/%Y")
    for fmt in formats:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def _split_page_sections(text: str) -> list[tuple[int | None, str]]:
    """Split text tagged with '[Page N]' markers into (page_number, body) pairs."""
    matches = list(PAGE_BLOCK_RE.finditer(text))
    if not matches:
        return [(1 if text.strip() else None, text)]

    sections: list[tuple[int | None, str]] = []
    for idx, match in enumerate(matches):
        page_num = int(match.group(1))
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        if body:
            sections.append((page_num, body))
    return sections


def _extract_single_line(pattern: re.Pattern[str], text: str) -> tuple[str | None, str | None]:
    match = pattern.search(text)
    if not match:
        return None, None
    value = match.group(1).strip()
    if not value:
        return None, None
    return value, match.group(0).strip()


def parse_document_text(text: str, document_type: str) -> DocumentExtractionOutput:
    """Deterministically extract structured document fields with page citations."""
    if not text.strip():
        return DocumentExtractionOutput(
            items=[],
            warnings=[f"No extractable text found in {document_type}."],
        )

    sections = _split_page_sections(text)

    # Document-level header fields may appear on page 1 (e.g., PO number, delivery date)
    global_po, _ = _extract_single_line(PO_NUMBER_RE, text)
    global_dest, _ = _extract_single_line(DESTINATION_RE, text)
    raw_global_date, _ = _extract_single_line(DELIVERY_DATE_RE, text)
    global_date = _parse_date_string(raw_global_date) if raw_global_date else None

    items: list[ExtractedDocumentItem] = []
    warnings: list[str] = []

    for page_num, body in sections:
        manufacturer, mfg_snip = _extract_single_line(MANUFACTURER_RE, body)
        model_number, model_snip = _extract_single_line(MODEL_RE, body)
        serial_number, serial_snip = _extract_single_line(SERIAL_RE, body)
        eq_name, name_snip = _extract_single_line(EQUIPMENT_NAME_RE, body)
        category, _ = _extract_single_line(CATEGORY_RE, body)
        po_num, po_snip = _extract_single_line(PO_NUMBER_RE, body)
        dest, dest_snip = _extract_single_line(DESTINATION_RE, body)
        raw_date, date_snip = _extract_single_line(DELIVERY_DATE_RE, body)
        delivery_date = _parse_date_string(raw_date) if raw_date else None

        qty_match = QUANTITY_RE.search(body)
        quantity: int | None = int(qty_match.group(1)) if qty_match else None
        unit: str | None = (
            qty_match.group(2).strip() if qty_match and qty_match.group(2) else None
        )
        qty_snip = qty_match.group(0).strip() if qty_match else None
        if not unit:
            unit, _ = _extract_single_line(UNIT_RE, body)

        specs: dict[str, str | int | float | bool] = {}
        voltage, volt_snip = _extract_single_line(SPEC_VOLTAGE_RE, body)
        if voltage:
            specs["voltage_rating"] = voltage
        amperage, amp_snip = _extract_single_line(SPEC_AMPERAGE_RE, body)
        if amperage:
            specs["amperage_rating"] = amperage
        enclosure, enc_snip = _extract_single_line(SPEC_ENCLOSURE_RE, body)
        if enclosure:
            specs["enclosure_rating"] = enclosure

        has_equipment_signal = any(
            v is not None
            for v in (manufacturer, model_number, serial_number, quantity, eq_name)
        ) or bool(specs)
        if not has_equipment_signal:
            continue

        confidences: dict[str, float] = {}
        if manufacturer:
            confidences["manufacturer"] = 0.95
        if model_number:
            confidences["model_number"] = 0.95
        if serial_number:
            confidences["serial_number"] = 0.95
        if quantity is not None:
            confidences["quantity"] = 0.95
        if dest or global_dest:
            confidences["destination"] = 0.90
        if po_num or global_po:
            confidences["purchase_order_number"] = 0.95

        snippets = [
            s
            for s in (
                po_snip,
                name_snip,
                mfg_snip,
                model_snip,
                serial_snip,
                qty_snip,
                dest_snip,
                date_snip,
                volt_snip,
                amp_snip,
                enc_snip,
            )
            if s
        ]

        items.append(
            ExtractedDocumentItem(
                name=eq_name,
                category=category,
                manufacturer=manufacturer,
                model_number=model_number,
                serial_number=serial_number,
                quantity=quantity,
                unit=unit,
                destination=dest or global_dest,
                delivery_date=delivery_date or global_date,
                purchase_order_number=po_num or global_po,
                specifications=specs,
                page_number=page_num,
                source_snippet=" | ".join(snippets) if snippets else None,
                field_confidences=confidences,
            )
        )

    if not items:
        warnings.append(
            f"Text was extracted from {document_type}, but no structured equipment records matched."
        )

    return DocumentExtractionOutput(items=items, warnings=warnings)
