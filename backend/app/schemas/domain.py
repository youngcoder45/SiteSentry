"""Phase 1 domain models for SiteSentry delivery verification."""

from datetime import date, datetime
from typing import Literal

from pydantic import Field, field_validator, model_validator

from app.schemas.base import (
    PROJECT_CODE_RE,
    ArtifactStatus,
    CertaintyStatus,
    ConditionStatus,
    ConfidenceScore,
    FindingSeverity,
    FindingType,
    InspectionStatus,
    ObservationRole,
    ProjectStatus,
    ReviewDecision,
    SiteSentryModel,
    SourceType,
    new_id,
    utc_now,
    validate_safe_filename,
    validate_sha256,
)


def _validate_storage_key(value: str) -> str:
    """Ensure internal storage keys are relative and contain no traversal."""
    if value.startswith(("/", "\\")) or ".." in value:
        raise ValueError("Storage key must be a safe relative reference.")
    return value


class ImageRegion(SiteSentryModel):
    """Normalized bounding region within an image or scanned page."""

    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    width: float = Field(gt=0.0, le=1.0)
    height: float = Field(gt=0.0, le=1.0)
    label: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def check_bounds(self) -> "ImageRegion":
        if self.x + self.width > 1.0001 or self.y + self.height > 1.0001:
            raise ValueError("Normalized region coordinates exceed [0.0, 1.0] bounds.")
        return self


class Evidence(SiteSentryModel):
    """Traceable provenance pointer linking an observation or finding to source material."""

    evidence_id: str = Field(default_factory=lambda: new_id("ev"))
    source_id: str = Field(min_length=1, max_length=64)
    source_type: SourceType
    page_number: int | None = Field(default=None, ge=1)
    region: ImageRegion | None = None
    attribute_name: str | None = Field(default=None, max_length=80)
    extracted_text: str | None = Field(default=None, max_length=4000)
    extraction_confidence: ConfidenceScore | None = None
    notes: str | None = Field(default=None, max_length=1000)
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_source_coordinates(self) -> "Evidence":
        if self.source_type == SourceType.PHOTOGRAPH and self.page_number is not None:
            raise ValueError("Photographs must not specify a page_number.")
        return self


class Project(SiteSentryModel):
    """Construction site project container."""

    project_id: str = Field(default_factory=lambda: new_id("proj"))
    name: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=2, max_length=64)
    site_location: str | None = Field(default=None, max_length=250)
    description: str | None = Field(default=None, max_length=2000)
    status: ProjectStatus = ProjectStatus.ACTIVE
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("code")
    @classmethod
    def check_project_code(cls, value: str) -> str:
        if not PROJECT_CODE_RE.match(value):
            raise ValueError(
                "Project code must be 2-64 alphanumeric characters with optional '-' or '_'."
            )
        return value

    @model_validator(mode="after")
    def check_timestamps(self) -> "Project":
        if self.updated_at < self.created_at:
            raise ValueError("updated_at cannot precede created_at.")
        return self


class Equipment(SiteSentryModel):
    """Normalized equipment attributes; unverified fields remain None."""

    equipment_id: str = Field(default_factory=lambda: new_id("eq"))
    project_id: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=120)
    manufacturer: str | None = Field(default=None, max_length=200)
    model_number: str | None = Field(default=None, max_length=120)
    serial_number: str | None = Field(default=None, max_length=120)
    quantity: int | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, max_length=40)
    destination: str | None = Field(default=None, max_length=250)
    purchase_order_ref: str | None = Field(default=None, max_length=120)
    expected_delivery_date: date | None = None
    specifications: dict[str, str | int | float | bool] = Field(default_factory=dict)


class Document(SiteSentryModel):
    """Uploaded digital project document (PO, delivery challan, or specification)."""

    document_id: str = Field(default_factory=lambda: new_id("doc"))
    project_id: str = Field(min_length=1, max_length=64)
    inspection_id: str | None = Field(default=None, min_length=1, max_length=64)
    source_type: Literal[
        SourceType.PURCHASE_ORDER,
        SourceType.DELIVERY_CHALLAN,
        SourceType.SPECIFICATION,
    ]
    filename: str = Field(min_length=1, max_length=255)
    mime_type: Literal["application/pdf", "image/png", "image/jpeg", "text/plain"]
    file_size_bytes: int = Field(gt=0)
    sha256: str
    page_count: int | None = Field(default=None, ge=1)
    storage_key: str = Field(min_length=1, max_length=512)
    parse_status: ArtifactStatus = ArtifactStatus.UPLOADED
    uploaded_at: datetime = Field(default_factory=utc_now)

    @field_validator("filename")
    @classmethod
    def check_filename(cls, value: str) -> str:
        return validate_safe_filename(value)

    @field_validator("sha256")
    @classmethod
    def check_sha256(cls, value: str) -> str:
        return validate_sha256(value)

    @field_validator("storage_key")
    @classmethod
    def check_storage_key(cls, value: str) -> str:
        return _validate_storage_key(value)


class Image(SiteSentryModel):
    """Uploaded physical construction-site photograph."""

    image_id: str = Field(default_factory=lambda: new_id("img"))
    project_id: str = Field(min_length=1, max_length=64)
    inspection_id: str | None = Field(default=None, min_length=1, max_length=64)
    source_type: Literal[SourceType.PHOTOGRAPH] = SourceType.PHOTOGRAPH
    filename: str = Field(min_length=1, max_length=255)
    mime_type: Literal["image/jpeg", "image/png", "image/webp"]
    file_size_bytes: int = Field(gt=0)
    sha256: str
    width_px: int | None = Field(default=None, ge=1)
    height_px: int | None = Field(default=None, ge=1)
    capture_timestamp: datetime | None = None
    location_hint: str | None = Field(default=None, max_length=250)
    storage_key: str = Field(min_length=1, max_length=512)
    analysis_status: ArtifactStatus = ArtifactStatus.UPLOADED
    uploaded_at: datetime = Field(default_factory=utc_now)

    @field_validator("filename")
    @classmethod
    def check_filename(cls, value: str) -> str:
        return validate_safe_filename(value)

    @field_validator("sha256")
    @classmethod
    def check_sha256(cls, value: str) -> str:
        return validate_sha256(value)

    @field_validator("storage_key")
    @classmethod
    def check_storage_key(cls, value: str) -> str:
        return _validate_storage_key(value)


class Observation(SiteSentryModel):
    """Raw structured extraction from a single document or photograph."""

    observation_id: str = Field(default_factory=lambda: new_id("obs"))
    inspection_id: str = Field(min_length=1, max_length=64)
    source_id: str = Field(min_length=1, max_length=64)
    source_type: SourceType
    observation_role: ObservationRole
    equipment: Equipment
    observed_condition: ConditionStatus = ConditionStatus.UNKNOWN
    observed_serial_numbers: list[str] = Field(default_factory=list)
    quantity_is_sufficiently_observable: bool | None = None
    extraction_confidence: ConfidenceScore | None = None
    field_confidences: dict[str, ConfidenceScore] = Field(default_factory=dict)
    evidence: list[Evidence] = Field(min_length=1)
    provider_name: str | None = Field(default=None, max_length=64)
    model_id: str | None = Field(default=None, max_length=120)
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_provenance_and_role(self) -> "Observation":
        if (
            self.source_type == SourceType.PHOTOGRAPH
            and self.observation_role != ObservationRole.PHYSICAL_OBSERVATION
        ):
            raise ValueError("Photograph observations must use role 'physical_observation'.")
        if (
            self.source_type != SourceType.PHOTOGRAPH
            and self.observation_role == ObservationRole.PHYSICAL_OBSERVATION
        ):
            raise ValueError("Document observations cannot use role 'physical_observation'.")
        for item in self.evidence:
            if item.source_id != self.source_id or item.source_type != self.source_type:
                raise ValueError(
                    "All evidence items on an Observation must reference its source_id and source_type."
                )
        return self


class Finding(SiteSentryModel):
    """Deterministic reconciliation result comparing expected vs. observed records."""

    finding_id: str = Field(default_factory=lambda: new_id("fnd"))
    inspection_id: str = Field(min_length=1, max_length=64)
    finding_type: FindingType
    attribute: str = Field(min_length=1, max_length=80)
    expected_value: str | None = Field(default=None, max_length=500)
    observed_value: str | None = Field(default=None, max_length=500)
    certainty: CertaintyStatus
    severity: FindingSeverity
    extraction_confidence: ConfidenceScore | None = None
    requires_human_review: bool = True
    summary: str = Field(min_length=1, max_length=1000)
    evidence: list[Evidence] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def enforce_evidence_and_escalation(self) -> "Finding":
        if self.certainty != CertaintyStatus.MISSING_EVIDENCE and len(self.evidence) == 0:
            raise ValueError(
                "Findings other than 'missing_evidence' must reference at least one Evidence item."
            )
        must_escalate = (
            self.certainty
            in {
                CertaintyStatus.UNCERTAIN,
                CertaintyStatus.MISMATCH,
                CertaintyStatus.MISSING_EVIDENCE,
                CertaintyStatus.CONFLICTING_EVIDENCE,
            }
            or self.severity == FindingSeverity.CRITICAL
        )
        if must_escalate and not self.requires_human_review:
            raise ValueError(
                "Uncertain, mismatched, missing, conflicting, or critical findings must require human review."
            )
        return self


class HumanReview(SiteSentryModel):
    """Human-in-the-loop verification decision for an inspection or finding."""

    review_id: str = Field(default_factory=lambda: new_id("rev"))
    inspection_id: str = Field(min_length=1, max_length=64)
    finding_id: str | None = Field(default=None, min_length=1, max_length=64)
    decision: ReviewDecision = ReviewDecision.PENDING
    reviewer_id: str = Field(min_length=1, max_length=64)
    rationale: str | None = Field(default=None, max_length=2000)
    override_value: str | None = Field(default=None, max_length=500)
    reviewed_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def require_rationale_for_rejection_or_followup(self) -> "HumanReview":
        if (
            self.decision in {ReviewDecision.REJECTED, ReviewDecision.NEEDS_FOLLOWUP}
            and not self.rationale
        ):
            raise ValueError(
                "A rationale is required when decision is 'rejected' or 'needs_followup'."
            )
        return self


class Inspection(SiteSentryModel):
    """Delivery verification session connecting documents, images, findings, and reviews."""

    inspection_id: str = Field(default_factory=lambda: new_id("insp"))
    project_id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    purchase_order_ref: str | None = Field(default=None, max_length=120)
    status: InspectionStatus = InspectionStatus.CREATED
    document_ids: list[str] = Field(default_factory=list)
    image_ids: list[str] = Field(default_factory=list)
    observations: list[Observation] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    reviews: list[HumanReview] = Field(default_factory=list)
    error_message: str | None = Field(default=None, max_length=2000)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime | None = None

    @model_validator(mode="after")
    def validate_inspection_state(self) -> "Inspection":
        if self.updated_at < self.created_at:
            raise ValueError("updated_at cannot precede created_at.")
        if self.completed_at is not None and self.completed_at < self.created_at:
            raise ValueError("completed_at cannot precede created_at.")
        if self.status == InspectionStatus.FAILED and not self.error_message:
            raise ValueError("Failed inspections must provide an error_message.")
        for obs in self.observations:
            if obs.inspection_id != self.inspection_id:
                raise ValueError("Observation inspection_id must match parent Inspection.")
        for fnd in self.findings:
            if fnd.inspection_id != self.inspection_id:
                raise ValueError("Finding inspection_id must match parent Inspection.")
        for rev in self.reviews:
            if rev.inspection_id != self.inspection_id:
                raise ValueError("HumanReview inspection_id must match parent Inspection.")
        return self


class InspectionSummary(SiteSentryModel):
    """Deterministic aggregate counts of findings for an inspection."""

    total_findings: int = Field(ge=0)
    verified_count: int = Field(ge=0)
    probable_count: int = Field(ge=0)
    uncertain_count: int = Field(ge=0)
    mismatch_count: int = Field(ge=0)
    missing_evidence_count: int = Field(ge=0)
    conflicting_evidence_count: int = Field(ge=0)
    human_review_required_count: int = Field(ge=0)

    @classmethod
    def from_findings(cls, findings: list[Finding]) -> "InspectionSummary":
        """Compute summary counts deterministically from a list of Findings."""
        return cls(
            total_findings=len(findings),
            verified_count=sum(1 for f in findings if f.certainty == CertaintyStatus.VERIFIED),
            probable_count=sum(1 for f in findings if f.certainty == CertaintyStatus.PROBABLE),
            uncertain_count=sum(1 for f in findings if f.certainty == CertaintyStatus.UNCERTAIN),
            mismatch_count=sum(1 for f in findings if f.certainty == CertaintyStatus.MISMATCH),
            missing_evidence_count=sum(
                1 for f in findings if f.certainty == CertaintyStatus.MISSING_EVIDENCE
            ),
            conflicting_evidence_count=sum(
                1 for f in findings if f.certainty == CertaintyStatus.CONFLICTING_EVIDENCE
            ),
            human_review_required_count=sum(1 for f in findings if f.requires_human_review),
        )


class InspectionReport(SiteSentryModel):
    """Evidence-backed inspection report returned by API and MCP tools."""

    inspection_id: str
    project_id: str
    title: str
    status: InspectionStatus
    purchase_order_ref: str | None = None
    summary: InspectionSummary
    findings: list[Finding]
    reviews: list[HumanReview] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=utc_now)
