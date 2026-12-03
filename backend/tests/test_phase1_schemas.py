"""Phase 1 tests covering all domain entities, validation rules, and JSON round-trips."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.schemas import (
    CertaintyStatus,
    ConditionStatus,
    Document,
    Equipment,
    Evidence,
    Finding,
    FindingSeverity,
    FindingType,
    HumanReview,
    Image,
    ImageRegion,
    Inspection,
    InspectionReport,
    InspectionStatus,
    InspectionSummary,
    Observation,
    ObservationRole,
    Project,
    ReviewDecision,
    SourceType,
)

VALID_SHA256 = "a" * 64


def test_project_valid_and_invalid_cases() -> None:
    proj = Project(name="Data Center A", code="DC-A01", site_location="Building A")
    assert proj.project_id.startswith("proj_")
    assert proj.status == "active"

    # Reject empty name, invalid code, extra field, and inverted timestamps
    with pytest.raises(ValidationError):
        Project(name="", code="DC-A01")
    with pytest.raises(ValidationError):
        Project(name="DC", code="bad code!")
    with pytest.raises(ValidationError):
        Project(name="DC", code="DC-A01", unknown_field=True)  # type: ignore[call-arg]

    now = datetime.now(UTC)
    with pytest.raises(ValidationError):
        Project(
            name="DC",
            code="DC-A01",
            created_at=now,
            updated_at=now - timedelta(minutes=1),
        )


def test_equipment_preserves_unknown_null_defaults() -> None:
    eq = Equipment(manufacturer="Example Electric", model_number="SWG-480-A")
    assert eq.equipment_id.startswith("eq_")
    assert eq.quantity is None
    assert eq.serial_number is None
    assert eq.destination is None

    with pytest.raises(ValidationError):
        Equipment(quantity=-5)


def test_document_and_image_security_validations() -> None:
    doc = Document(
        project_id="proj_123",
        source_type=SourceType.PURCHASE_ORDER,
        filename="PO-001.pdf",
        mime_type="application/pdf",
        file_size_bytes=1024,
        sha256=VALID_SHA256.upper(),
        page_count=2,
        storage_key="projects/proj_123/PO-001.pdf",
    )
    assert doc.sha256 == VALID_SHA256

    # Reject photograph source_type on Document, traversal filename, and absolute storage_key
    with pytest.raises(ValidationError):
        Document(
            project_id="proj_123",
            source_type=SourceType.PHOTOGRAPH,  # type: ignore[arg-type]
            filename="photo.jpg",
            mime_type="image/jpeg",
            file_size_bytes=100,
            sha256=VALID_SHA256,
            storage_key="projects/proj_123/photo.jpg",
        )
    with pytest.raises(ValidationError):
        Document(
            project_id="proj_123",
            source_type=SourceType.PURCHASE_ORDER,
            filename="../secret.pdf",
            mime_type="application/pdf",
            file_size_bytes=100,
            sha256=VALID_SHA256,
            storage_key="projects/proj_123/secret.pdf",
        )
    with pytest.raises(ValidationError):
        Image(
            project_id="proj_123",
            filename="bay2.jpg",
            mime_type="image/jpeg",
            file_size_bytes=500,
            sha256="not-a-sha256",
            storage_key="/etc/passwd",
        )


def test_evidence_and_region_bounds() -> None:
    region = ImageRegion(x=0.1, y=0.2, width=0.5, height=0.4, label="nameplate")
    ev = Evidence(
        source_id="img_123",
        source_type=SourceType.PHOTOGRAPH,
        region=region,
        extracted_text="SWG-480-A",
        extraction_confidence=0.95,
    )
    assert ev.evidence_id.startswith("ev_")

    with pytest.raises(ValidationError):
        ImageRegion(x=0.8, y=0.1, width=0.5, height=0.2)

    with pytest.raises(ValidationError):
        Evidence(
            source_id="img_123",
            source_type=SourceType.PHOTOGRAPH,
            page_number=1,
        )

    with pytest.raises(ValidationError):
        Evidence(
            source_id="doc_123",
            source_type=SourceType.PURCHASE_ORDER,
            extraction_confidence=1.2,
        )


def test_observation_provenance_and_role_guards() -> None:
    ev = Evidence(
        source_id="img_001",
        source_type=SourceType.PHOTOGRAPH,
        notes="Label blurred",
    )
    obs = Observation(
        inspection_id="insp_001",
        source_id="img_001",
        source_type=SourceType.PHOTOGRAPH,
        observation_role=ObservationRole.PHYSICAL_OBSERVATION,
        equipment=Equipment(),
        observed_condition=ConditionStatus.UNREADABLE_LABEL,
        quantity_is_sufficiently_observable=False,
        extraction_confidence=0.35,
        evidence=[ev],
    )
    assert obs.equipment.model_number is None

    # Mismatched role for photograph
    with pytest.raises(ValidationError):
        Observation(
            inspection_id="insp_001",
            source_id="img_001",
            source_type=SourceType.PHOTOGRAPH,
            observation_role=ObservationRole.EXPECTED_RECORD,
            equipment=Equipment(),
            evidence=[ev],
        )

    # Mismatched evidence source_id
    with pytest.raises(ValidationError):
        Observation(
            inspection_id="insp_001",
            source_id="img_999",
            source_type=SourceType.PHOTOGRAPH,
            observation_role=ObservationRole.PHYSICAL_OBSERVATION,
            equipment=Equipment(),
            evidence=[ev],
        )


def test_finding_evidence_and_escalation_rules() -> None:
    po_ev = Evidence(
        source_id="doc_001",
        source_type=SourceType.PURCHASE_ORDER,
        page_number=1,
        extracted_text="Qty: 10",
    )
    # Valid missing_evidence finding without photo evidence
    missing = Finding(
        inspection_id="insp_001",
        finding_type=FindingType.MISSING_EVIDENCE,
        attribute="photograph",
        expected_value="Site photograph",
        observed_value=None,
        certainty=CertaintyStatus.MISSING_EVIDENCE,
        severity=FindingSeverity.WARNING,
        requires_human_review=True,
        summary="No physical site photographs uploaded for verification.",
    )
    assert missing.finding_id.startswith("fnd_")

    # Mismatch without evidence must fail
    with pytest.raises(ValidationError):
        Finding(
            inspection_id="insp_001",
            finding_type=FindingType.QUANTITY_MISMATCH,
            attribute="quantity",
            expected_value="10",
            observed_value="9",
            certainty=CertaintyStatus.MISMATCH,
            severity=FindingSeverity.CRITICAL,
            requires_human_review=True,
            summary="Quantity mismatch.",
            evidence=[],
        )

    # Mismatch with requires_human_review=False must fail
    with pytest.raises(ValidationError):
        Finding(
            inspection_id="insp_001",
            finding_type=FindingType.QUANTITY_MISMATCH,
            attribute="quantity",
            expected_value="10",
            observed_value="9",
            certainty=CertaintyStatus.MISMATCH,
            severity=FindingSeverity.CRITICAL,
            requires_human_review=False,
            summary="Quantity mismatch.",
            evidence=[po_ev],
        )


def test_human_review_and_inspection_state_validation() -> None:
    with pytest.raises(ValidationError):
        HumanReview(
            inspection_id="insp_001",
            finding_id="fnd_001",
            decision=ReviewDecision.REJECTED,
            reviewer_id="eng_01",
            rationale=None,
        )

    with pytest.raises(ValidationError):
        Inspection(
            project_id="proj_001",
            title="Failed run without message",
            status=InspectionStatus.FAILED,
        )


def test_canonical_json_example_roundtrip() -> None:
    fixture_path = (
        Path(__file__).resolve().parents[2]
        / "docs"
        / "examples"
        / "switchgear_delivery_inspection.json"
    )
    raw = json.loads(fixture_path.read_text(encoding="utf-8"))

    project = Project.model_validate(raw["project"])
    documents = [Document.model_validate(d) for d in raw["documents"]]
    images = [Image.model_validate(i) for i in raw["images"]]
    inspection = Inspection.model_validate(raw["inspection"])

    assert project.code == "DC-CAMPUS-A"
    assert len(documents) == 1
    assert len(images) == 1
    assert len(inspection.observations) == 2
    assert len(inspection.findings) == 2
    assert len(inspection.reviews) == 1

    summary = InspectionSummary.from_findings(inspection.findings)
    report = InspectionReport(
        inspection_id=inspection.inspection_id,
        project_id=inspection.project_id,
        title=inspection.title,
        status=inspection.status,
        purchase_order_ref=inspection.purchase_order_ref,
        summary=summary,
        findings=inspection.findings,
        reviews=inspection.reviews,
    )
    serialized = report.model_dump_json()
    rehydrated = InspectionReport.model_validate_json(serialized)
    assert rehydrated.summary.verified_count == 1
    assert rehydrated.summary.mismatch_count == 1
    assert rehydrated.summary.human_review_required_count == 1
