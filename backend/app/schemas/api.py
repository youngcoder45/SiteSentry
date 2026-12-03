"""API request and composite response models for the inspection workflow."""

from pydantic import Field

from app.schemas.base import ReviewDecision, SiteSentryModel
from app.schemas.domain import (
    Document,
    Image,
    Inspection,
    InspectionSummary,
)


class ProjectCreate(SiteSentryModel):
    """Payload for creating a construction project."""

    name: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=2, max_length=64)
    site_location: str | None = Field(default=None, max_length=250)
    description: str | None = Field(default=None, max_length=2000)


class InspectionCreate(SiteSentryModel):
    """Payload for creating a delivery verification inspection."""

    project_id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    purchase_order_ref: str | None = Field(default=None, max_length=120)


class ReviewCreate(SiteSentryModel):
    """Payload for recording a human review decision on a finding."""

    finding_id: str = Field(min_length=1, max_length=64)
    reviewer_id: str = Field(min_length=1, max_length=64)
    decision: ReviewDecision
    rationale: str | None = Field(default=None, max_length=2000)
    override_value: str | None = Field(default=None, max_length=500)


class InspectionDetail(SiteSentryModel):
    """Inspection state with its uploaded artifacts and current summary."""

    inspection: Inspection
    documents: list[Document] = Field(default_factory=list)
    images: list[Image] = Field(default_factory=list)
    summary: InspectionSummary
