"""Phase 4 tests for the deterministic reconciliation engine and its findings."""

from io import BytesIO

import fitz
from PIL import Image as PILImage

from app.ai.providers.mock import MockAIProvider
from app.schemas import (
    CertaintyStatus,
    ConditionStatus,
    Equipment,
    Evidence,
    Finding,
    FindingSeverity,
    FindingType,
    Observation,
    ObservationRole,
    SourceType,
)
from app.services.documents.extractor import DocumentIntelligenceService
from app.services.documents.ocr import OCRResult
from app.services.images.analyzer import ImageIntelligenceService
from app.services.reconciliation import ReconciliationResult, reconcile_observations

INSPECTION_ID = "insp_phase4"


def _expected(
    *,
    model: str | None = "SWG-480-A",
    manufacturer: str | None = "Example Electric",
    quantity: int | None = 10,
    destination: str | None = "Building A, Floor 3",
    source_id: str = "doc_po",
    source_type: SourceType = SourceType.PURCHASE_ORDER,
) -> Observation:
    evidence = Evidence(
        source_id=source_id,
        source_type=source_type,
        page_number=1,
        attribute_name="equipment_record",
        extracted_text=f"{model} quantity {quantity}",
        extraction_confidence=0.96,
    )
    return Observation(
        inspection_id=INSPECTION_ID,
        source_id=source_id,
        source_type=source_type,
        observation_role=ObservationRole.EXPECTED_RECORD,
        equipment=Equipment(
            model_number=model,
            manufacturer=manufacturer,
            quantity=quantity,
            destination=destination,
        ),
        extraction_confidence=0.96,
        evidence=[evidence],
    )


def _delivery(
    *,
    model: str | None = "SWG-480-A",
    manufacturer: str | None = "Example Electric",
    quantity: int | None = 9,
    destination: str | None = "Building A, Floor 3",
    source_id: str = "doc_challan",
) -> Observation:
    evidence = Evidence(
        source_id=source_id,
        source_type=SourceType.DELIVERY_CHALLAN,
        page_number=1,
        attribute_name="equipment_record",
        extracted_text=f"{model} quantity {quantity}",
        extraction_confidence=0.94,
    )
    return Observation(
        inspection_id=INSPECTION_ID,
        source_id=source_id,
        source_type=SourceType.DELIVERY_CHALLAN,
        observation_role=ObservationRole.DELIVERY_RECORD,
        equipment=Equipment(
            model_number=model,
            manufacturer=manufacturer,
            quantity=quantity,
            destination=destination,
        ),
        extraction_confidence=0.94,
        evidence=[evidence],
    )


def _photo(
    *,
    source_id: str,
    serials: list[str],
    model: str | None = "SWG-480-A",
    manufacturer: str | None = "Example Electric",
    destination: str | None = None,
    condition: ConditionStatus = ConditionStatus.UNKNOWN,
    confidence: float = 0.90,
) -> Observation:
    evidence = Evidence(
        source_id=source_id,
        source_type=SourceType.PHOTOGRAPH,
        attribute_name="equipment_label",
        extracted_text=", ".join(serials) if serials else None,
        extraction_confidence=confidence,
    )
    return Observation(
        inspection_id=INSPECTION_ID,
        source_id=source_id,
        source_type=SourceType.PHOTOGRAPH,
        observation_role=ObservationRole.PHYSICAL_OBSERVATION,
        equipment=Equipment(
            model_number=model,
            manufacturer=manufacturer,
            serial_number=serials[0] if serials else None,
            quantity=len(serials) or None,
            destination=destination,
        ),
        observed_condition=condition,
        observed_serial_numbers=list(serials),
        quantity_is_sufficiently_observable=len(serials) >= 2,
        extraction_confidence=confidence,
        evidence=[evidence],
    )


def _findings(
    result: ReconciliationResult,
    finding_type: FindingType | None = None,
    attribute: str | None = None,
) -> list[Finding]:
    return [
        finding
        for finding in result.findings
        if (finding_type is None or finding.finding_type == finding_type)
        and (attribute is None or finding.attribute == attribute)
    ]


def _photo_set() -> list[Observation]:
    return [
        _photo(source_id="img_1", serials=["SN-001", "SN-002", "SN-003"]),
        _photo(source_id="img_2", serials=["SN-004", "SN-005", "SN-006"]),
        _photo(source_id="img_3", serials=["SN-007", "SN-008", "SN-009", "SN-010"]),
    ]


def test_exact_match_is_verified_and_needs_no_review() -> None:
    result = reconcile_observations(INSPECTION_ID, [_expected(quantity=10), *_photo_set()])

    quantity = _findings(result, FindingType.EXACT_MATCH, "quantity")[0]
    assert quantity.expected_value == "10"
    assert quantity.observed_value == "10"
    assert quantity.certainty == CertaintyStatus.VERIFIED
    assert quantity.severity == FindingSeverity.INFO
    assert quantity.requires_human_review is False

    assert _findings(result, FindingType.EXACT_MATCH, "model_number")
    assert _findings(result, FindingType.EXACT_MATCH, "manufacturer")
    assert result.summary.mismatch_count == 0
    assert result.summary.human_review_required_count == 0


def test_ten_expected_nine_observed_reports_quantity_mismatch() -> None:
    photos = [
        _photo(source_id="img_1", serials=["SN-001", "SN-002", "SN-003"]),
        _photo(source_id="img_2", serials=["SN-004", "SN-005", "SN-006"]),
        _photo(source_id="img_3", serials=["SN-007", "SN-008", "SN-009"]),
    ]
    result = reconcile_observations(INSPECTION_ID, [_expected(quantity=10), *photos])

    quantity = _findings(result, FindingType.QUANTITY_MISMATCH, "quantity")[0]
    assert quantity.expected_value == "10"
    assert quantity.observed_value == "9"
    assert quantity.certainty == CertaintyStatus.MISMATCH
    assert quantity.severity == FindingSeverity.CRITICAL
    assert quantity.requires_human_review is True

    source_types = {item.source_type for item in quantity.evidence}
    assert SourceType.PURCHASE_ORDER in source_types
    assert SourceType.PHOTOGRAPH in source_types
    assert result.summary.mismatch_count == 1
    assert result.summary.human_review_required_count >= 1


def test_unreadable_model_number_never_fabricates_a_mismatch() -> None:
    photos = [
        _photo(
            source_id="img_1",
            serials=["SN-001", "SN-002", "SN-003"],
            model=None,
            manufacturer=None,
        )
    ]
    result = reconcile_observations(INSPECTION_ID, [_expected(quantity=3), *photos])

    unreadable = _findings(result, FindingType.UNREADABLE_LABEL, "model_number")
    assert len(unreadable) == 1
    assert unreadable[0].certainty == CertaintyStatus.UNCERTAIN
    assert unreadable[0].requires_human_review is True
    assert unreadable[0].observed_value is None

    assert _findings(result, FindingType.MODEL_MISMATCH) == []
    assert _findings(result, FindingType.EXACT_MATCH, "quantity")


def test_single_serial_photograph_is_insufficient_visual_evidence() -> None:
    photos = [_photo(source_id="img_1", serials=["SN-001"])]
    result = reconcile_observations(INSPECTION_ID, [_expected(quantity=10), *photos])

    insufficient = _findings(result, FindingType.INSUFFICIENT_VISUAL_EVIDENCE, "quantity")
    assert len(insufficient) == 1
    assert insufficient[0].certainty == CertaintyStatus.UNCERTAIN
    assert insufficient[0].observed_value is None
    assert insufficient[0].requires_human_review is True
    assert "Partial per-photograph counts (1)" in insufficient[0].summary
    assert _findings(result, FindingType.QUANTITY_MISMATCH) == []


def test_conflicting_purchase_order_and_challan_requires_human_resolution() -> None:
    result = reconcile_observations(
        INSPECTION_ID,
        [
            _expected(quantity=10),
            _delivery(quantity=9),
            _photo(source_id="img_1", serials=[f"SN-{n:03d}" for n in range(1, 10)]),
        ],
    )

    conflict = _findings(result, FindingType.CONFLICTING_DOCUMENTS, "quantity")[0]
    assert conflict.certainty == CertaintyStatus.CONFLICTING_EVIDENCE
    assert conflict.severity == FindingSeverity.CRITICAL
    assert conflict.requires_human_review is True
    assert conflict.expected_value == "10"
    assert conflict.observed_value == "9"

    source_types = {item.source_type for item in conflict.evidence}
    assert source_types == {SourceType.PURCHASE_ORDER, SourceType.DELIVERY_CHALLAN}
    assert all(item.page_number == 1 for item in conflict.evidence)


def test_missing_expected_record_produces_missing_evidence_without_fabrication() -> None:
    result = reconcile_observations(
        INSPECTION_ID, [_photo(source_id="img_1", serials=["SN-001", "SN-002"])]
    )

    missing = _findings(result, FindingType.MISSING_EVIDENCE, "expected_record")
    assert len(missing) == 1
    assert missing[0].evidence == []
    assert missing[0].certainty == CertaintyStatus.MISSING_EVIDENCE
    assert missing[0].requires_human_review is True


def test_duplicate_photographs_do_not_double_count_units() -> None:
    photos = [
        _photo(source_id="img_dup_a", serials=["SN-001", "SN-002", "SN-003"]),
        _photo(source_id="img_dup_b", serials=["SN-001", "SN-002", "SN-003"]),
    ]
    result = reconcile_observations(INSPECTION_ID, [_expected(quantity=3), *photos])

    quantity = _findings(result, FindingType.EXACT_MATCH, "quantity")[0]
    assert quantity.observed_value == "3"
    assert _findings(result, FindingType.QUANTITY_MISMATCH) == []


def test_model_and_manufacturer_mismatches_are_escalated() -> None:
    photos = [
        _photo(
            source_id="img_1",
            serials=["SN-001", "SN-002", "SN-003"],
            model="SWG-999-Z",
            manufacturer="Other Corp",
        )
    ]
    result = reconcile_observations(INSPECTION_ID, [_expected(quantity=3), *photos])

    model_finding = _findings(result, FindingType.MODEL_MISMATCH, "model_number")[0]
    assert model_finding.certainty == CertaintyStatus.MISMATCH
    assert model_finding.severity == FindingSeverity.CRITICAL
    assert model_finding.observed_value == "SWG-999-Z"
    assert model_finding.requires_human_review is True

    manufacturer_finding = _findings(
        result, FindingType.MANUFACTURER_MISMATCH, "manufacturer"
    )[0]
    assert manufacturer_finding.certainty == CertaintyStatus.MISMATCH
    assert manufacturer_finding.severity == FindingSeverity.WARNING
    assert manufacturer_finding.requires_human_review is True


def test_visible_packaging_damage_becomes_a_probable_finding() -> None:
    photos = [
        _photo(
            source_id="img_1",
            serials=["SN-001", "SN-002"],
            condition=ConditionStatus.DAMAGED_PACKAGING,
        )
    ]
    result = reconcile_observations(INSPECTION_ID, [_expected(quantity=2), *photos])

    damage = _findings(result, FindingType.DAMAGED_PACKAGING, "condition")[0]
    assert damage.certainty == CertaintyStatus.PROBABLE
    assert damage.severity == FindingSeverity.WARNING
    assert damage.requires_human_review is True
    assert damage.observed_value == "damaged_packaging"


def test_destination_mismatch_requires_independent_observation() -> None:
    photos = [
        _photo(
            source_id="img_1",
            serials=["SN-001", "SN-002", "SN-003"],
            destination="Building B, Floor 4",
        )
    ]
    result = reconcile_observations(INSPECTION_ID, [_expected(quantity=3), *photos])

    destination = _findings(result, FindingType.DESTINATION_MISMATCH, "destination")[0]
    assert destination.expected_value == "Building A, Floor 3"
    assert destination.observed_value == "Building B, Floor 4"
    assert destination.severity == FindingSeverity.WARNING

    # Without an independently observed destination no finding is invented.
    silent = reconcile_observations(
        INSPECTION_ID,
        [_expected(quantity=3), _photo(source_id="img_2", serials=["SN-001", "SN-002"])],
    )
    assert _findings(silent, FindingType.DESTINATION_MISMATCH) == []


def test_multiple_expected_records_are_reconciled_by_model() -> None:
    expected_switchgear = _expected(model="SWG-480-A", quantity=10)
    expected_transformer = _expected(model="TRN-1500-B", quantity=2, source_id="doc_po")

    photos = [
        _photo(source_id="img_swg", serials=[f"SN-SWG-{n:03d}" for n in range(1, 11)]),
        _photo(
            source_id="img_trn",
            serials=["SN-TRN-001", "SN-TRN-002"],
            model="TRN-1500-B",
        ),
    ]
    result = reconcile_observations(
        INSPECTION_ID, [expected_switchgear, expected_transformer, *photos]
    )

    quantity_matches = _findings(result, FindingType.EXACT_MATCH, "quantity")
    assert len(quantity_matches) == 2
    assert {finding.expected_value for finding in quantity_matches} == {"10", "2"}
    assert _findings(result, FindingType.QUANTITY_MISMATCH) == []


def _build_purchase_order_pdf(text: str) -> bytes:
    doc = fitz.open()
    try:
        page = doc.new_page()
        page.insert_text((72, 72), text, fontsize=11)
        return doc.tobytes()
    finally:
        doc.close()


def _photo_bytes() -> bytes:
    buffer = BytesIO()
    PILImage.new("RGB", (1200, 800), color=(205, 205, 205)).save(buffer, format="JPEG")
    return buffer.getvalue()


class FakeOCR:
    def __init__(self, text: str) -> None:
        self.text = text

    def extract_text(self, image_bytes: bytes) -> OCRResult:
        assert image_bytes
        return OCRResult(text=self.text, confidence=0.88)


def test_end_to_end_purchase_order_and_photographs_detect_short_delivery() -> None:
    po_pdf = _build_purchase_order_pdf(
        "PURCHASE ORDER\n"
        "Purchase Order: PO-001\n"
        "Manufacturer: Example Electric\n"
        "Model Number: SWG-480-A\n"
        "Quantity: 10 units\n"
        "Destination: Building A, Floor 3\n"
    )
    document_service = DocumentIntelligenceService(ai_provider=MockAIProvider())
    document_result = document_service.extract_from_bytes(
        file_bytes=po_pdf,
        filename="PO-001.pdf",
        mime_type="application/pdf",
        source_type=SourceType.PURCHASE_ORDER,
        project_id="proj_dc1",
        inspection_id=INSPECTION_ID,
    )
    assert len(document_result.observations) == 1

    observations = list(document_result.observations)
    for start in (1, 4, 7):
        label_text = (
            "MFR: Example Electric\n"
            "MODEL NO: SWG-480-A\n"
            + "\n".join(f"S/N: SN-{number:03d}" for number in range(start, start + 3))
        )
        image_service = ImageIntelligenceService(
            ai_provider=MockAIProvider(), ocr_backend=FakeOCR(label_text)
        )
        image_result = image_service.analyze_from_bytes(
            file_bytes=_photo_bytes(),
            filename=f"delivery_photo_{start}.jpg",
            mime_type="image/jpeg",
            project_id="proj_dc1",
            inspection_id=INSPECTION_ID,
        )
        assert image_result.observation.quantity_is_sufficiently_observable is True
        observations.append(image_result.observation)

    result = reconcile_observations(INSPECTION_ID, observations)

    quantity = _findings(result, FindingType.QUANTITY_MISMATCH, "quantity")[0]
    assert quantity.expected_value == "10"
    assert quantity.observed_value == "9"
    assert quantity.certainty == CertaintyStatus.MISMATCH

    document_evidence = [
        item
        for item in quantity.evidence
        if item.source_type == SourceType.PURCHASE_ORDER
    ]
    image_evidence = [
        item for item in quantity.evidence if item.source_type == SourceType.PHOTOGRAPH
    ]
    assert document_evidence and document_evidence[0].page_number == 1
    assert image_evidence
    assert result.summary.mismatch_count == 1
