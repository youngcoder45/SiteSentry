"""Shared base schemas, identifiers, timestamps, validation helpers, and domain enums."""

import re
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,254}$")
SHA256_HEX_RE = re.compile(r"^[a-fA-F0-9]{64}$")
PROJECT_CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,63}$")

ConfidenceScore = Annotated[float, Field(ge=0.0, le=1.0)]


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(UTC)


def new_id(prefix: str) -> str:
    """Generate a prefixed short UUID identifier (e.g., proj_a1b2c3d4e5f6)."""
    return f"{prefix}_{uuid4().hex[:12]}"


def validate_safe_filename(value: str) -> str:
    """Reject path traversal, directory separators, and malformed filenames."""
    if "/" in value or "\\" in value or ".." in value:
        raise ValueError("Filename must not contain path separators or traversal sequences.")
    if not SAFE_FILENAME_RE.match(value):
        raise ValueError(
            "Filename must start with an alphanumeric character and use only letters, digits, '.', '_', or '-'."
        )
    return value


def validate_sha256(value: str) -> str:
    """Ensure SHA-256 digests are normalized 64-character lowercase hex strings."""
    if not SHA256_HEX_RE.match(value):
        raise ValueError("SHA-256 digest must be a 64-character hexadecimal string.")
    return value.lower()


class ProjectStatus(StrEnum):
    """Lifecycle status of a construction project."""

    ACTIVE = "active"
    ARCHIVED = "archived"


class ArtifactStatus(StrEnum):
    """Processing status of an uploaded document or photograph."""

    UPLOADED = "uploaded"
    PROCESSING = "processing"
    PROCESSED = "processed"
    FAILED = "failed"


class CertaintyStatus(StrEnum):
    """Deterministic reconciliation certainty states."""

    VERIFIED = "verified"
    PROBABLE = "probable"
    UNCERTAIN = "uncertain"
    MISMATCH = "mismatch"
    MISSING_EVIDENCE = "missing_evidence"
    CONFLICTING_EVIDENCE = "conflicting_evidence"


class InspectionStatus(StrEnum):
    """Lifecycle states of a delivery verification inspection."""

    CREATED = "created"
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    NEEDS_REVIEW = "needs_review"


class SourceType(StrEnum):
    """Supported evidence source artifact types."""

    PURCHASE_ORDER = "purchase_order"
    DELIVERY_CHALLAN = "delivery_challan"
    SPECIFICATION = "specification"
    PHOTOGRAPH = "photograph"


class ObservationRole(StrEnum):
    """Role of an extracted observation in delivery reconciliation."""

    EXPECTED_RECORD = "expected_record"
    DELIVERY_RECORD = "delivery_record"
    PHYSICAL_OBSERVATION = "physical_observation"


class ConditionStatus(StrEnum):
    """Observed physical condition of equipment or packaging."""

    UNKNOWN = "unknown"
    INTACT = "intact"
    DAMAGED_PACKAGING = "damaged_packaging"
    DAMAGED_EQUIPMENT = "damaged_equipment"
    UNREADABLE_LABEL = "unreadable_label"


class FindingType(StrEnum):
    """Categorized reconciliation outcome types."""

    EXACT_MATCH = "exact_match"
    QUANTITY_MISMATCH = "quantity_mismatch"
    MODEL_MISMATCH = "model_mismatch"
    MANUFACTURER_MISMATCH = "manufacturer_mismatch"
    DESTINATION_MISMATCH = "destination_mismatch"
    CONFLICTING_DOCUMENTS = "conflicting_documents"
    UNREADABLE_LABEL = "unreadable_label"
    DAMAGED_PACKAGING = "damaged_packaging"
    MISSING_EVIDENCE = "missing_evidence"
    INSUFFICIENT_VISUAL_EVIDENCE = "insufficient_visual_evidence"
    UNCERTAIN_OBSERVATION = "uncertain_observation"


class FindingSeverity(StrEnum):
    """Operational severity of a finding."""

    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class ReviewDecision(StrEnum):
    """Human-in-the-loop review decisions."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    NEEDS_FOLLOWUP = "needs_followup"


class SiteSentryModel(BaseModel):
    """Base Pydantic model enforcing strict validation and clean serialization."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )
