"""Inspection workflow orchestration: uploads, analysis, reports, and human review.

The workflow owns state transitions so that both the REST API (and later the MCP
server) share identical rules:

* Uploading an artifact invalidates previous findings and returns the inspection to
  ``pending``, because the evidence base changed.
* Analysis is synchronous, sets ``processing`` before doing work (so an interrupted
  run is identifiable), replaces findings deterministically, and clears prior reviews.
* An inspection becomes ``completed`` only when every finding that requires human
  review has a non-pending decision; otherwise it is ``needs_review``.
"""

from collections.abc import Callable
from typing import Literal

from app.ai.providers.base import AIProvider, ProviderUnavailableError
from app.repositories.inspections import InspectionRepository
from app.repositories.projects import ProjectRepository
from app.schemas import (
    Document,
    Finding,
    HumanReview,
    Image,
    Inspection,
    InspectionReport,
    InspectionStatus,
    InspectionSummary,
    Project,
    ReviewDecision,
    utc_now,
)
from app.schemas.api import InspectionDetail
from app.services.documents.extractor import (
    DocumentExtractionResponse,
    DocumentIntelligenceService,
    DocumentSourceType,
)
from app.services.documents.ocr import OCRBackend
from app.services.images.analyzer import ImageAnalysisResponse, ImageIntelligenceService
from app.services.reconciliation import reconcile_observations
from app.services.storage import FileStorage

ArtifactKind = Literal["document", "photograph"]


class ProjectNotFoundError(Exception):
    """Raised when a referenced project does not exist."""


class DuplicateProjectCodeError(Exception):
    """Raised when a project code is already in use."""


class InspectionNotFoundError(Exception):
    """Raised when a referenced inspection does not exist."""


class DuplicateArtifactError(Exception):
    """Raised when identical bytes are uploaded twice to the same inspection."""


class FindingNotFoundError(Exception):
    """Raised when a finding does not belong to the referenced inspection."""


def derive_inspection_status(
    findings: list[Finding], reviews: list[HumanReview]
) -> InspectionStatus:
    """Compute status from unresolved review requirements."""
    required = [finding.finding_id for finding in findings if finding.requires_human_review]
    if not required:
        return InspectionStatus.COMPLETED

    decisions: dict[str, ReviewDecision] = {}
    for review in reviews:
        if review.finding_id is not None:
            decisions[review.finding_id] = review.decision

    if all(
        decisions.get(finding_id, ReviewDecision.PENDING) != ReviewDecision.PENDING
        for finding_id in required
    ):
        return InspectionStatus.COMPLETED
    return InspectionStatus.NEEDS_REVIEW


class InspectionWorkflowService:
    """Coordinates repositories, file storage, extraction, and reconciliation."""

    def __init__(
        self,
        *,
        project_repository: ProjectRepository,
        inspection_repository: InspectionRepository,
        storage: FileStorage,
        provider_factory: Callable[[], AIProvider],
        ocr_backend: OCRBackend | None = None,
        max_upload_size_mb: int = 25,
    ) -> None:
        self._projects = project_repository
        self._inspections = inspection_repository
        self._storage = storage
        self._provider_factory = provider_factory
        self._ocr_backend = ocr_backend
        self._max_upload_size_mb = max_upload_size_mb

    # ------------------------------------------------------------------ projects

    def create_project(
        self,
        *,
        name: str,
        code: str,
        site_location: str | None = None,
        description: str | None = None,
    ) -> Project:
        if self._projects.get_by_code(code) is not None:
            raise DuplicateProjectCodeError(f"Project code '{code}' is already in use.")
        project = Project(
            name=name,
            code=code.upper(),
            site_location=site_location,
            description=description,
        )
        return self._projects.create(project)

    def list_projects(self) -> list[Project]:
        return self._projects.list()

    def get_project(self, project_id: str) -> Project:
        project = self._projects.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"Project '{project_id}' was not found.")
        return project

    # --------------------------------------------------------------- inspections

    def create_inspection(
        self,
        *,
        project_id: str,
        title: str,
        purchase_order_ref: str | None = None,
    ) -> Inspection:
        self.get_project(project_id)
        inspection = Inspection(
            project_id=project_id,
            title=title,
            purchase_order_ref=purchase_order_ref,
        )
        return self._inspections.create(inspection)

    def list_inspections(self, project_id: str | None = None) -> list[Inspection]:
        if project_id is None:
            return self._inspections.list_all()
        self.get_project(project_id)
        return self._inspections.list_for_project(project_id)

    def get_inspection(self, inspection_id: str) -> Inspection:
        inspection = self._inspections.get(inspection_id)
        if inspection is None:
            raise InspectionNotFoundError(f"Inspection '{inspection_id}' was not found.")
        return inspection

    def get_inspection_detail(self, inspection_id: str) -> InspectionDetail:
        inspection = self.get_inspection(inspection_id)
        return InspectionDetail(
            inspection=inspection,
            documents=self._inspections.documents(inspection_id),
            images=self._inspections.images(inspection_id),
            summary=InspectionSummary.from_findings(inspection.findings),
        )

    # ------------------------------------------------------------------ uploads

    def upload_document(
        self,
        inspection_id: str,
        *,
        file_bytes: bytes,
        filename: str,
        mime_type: Literal["application/pdf", "image/png", "image/jpeg", "text/plain"],
        source_type: DocumentSourceType,
    ) -> DocumentExtractionResponse:
        inspection = self.get_inspection(inspection_id)
        service = DocumentIntelligenceService(
            ai_provider=self._provider(),
            ocr_backend=self._ocr_backend,
            max_upload_size_mb=self._max_upload_size_mb,
        )
        result = service.extract_from_bytes(
            file_bytes=file_bytes,
            filename=filename,
            mime_type=mime_type,
            source_type=source_type,
            project_id=inspection.project_id,
            inspection_id=inspection_id,
        )
        document: Document = result.document
        if self._inspections.artifact_exists(
            inspection_id, document.sha256, "document"
        ):
            raise DuplicateArtifactError(
                "This document has already been uploaded to this inspection."
            )

        self._storage.save_bytes(document.storage_key, file_bytes)
        self._inspections.add_document(document, result.observations)
        self._invalidate_findings(inspection_id)
        return result

    def upload_photograph(
        self,
        inspection_id: str,
        *,
        file_bytes: bytes,
        filename: str,
        mime_type: Literal["image/jpeg", "image/png", "image/webp"],
        location_hint: str | None = None,
    ) -> ImageAnalysisResponse:
        inspection = self.get_inspection(inspection_id)
        service = ImageIntelligenceService(
            ai_provider=self._provider(),
            ocr_backend=self._ocr_backend,
            max_upload_size_mb=self._max_upload_size_mb,
        )
        result = service.analyze_from_bytes(
            file_bytes=file_bytes,
            filename=filename,
            mime_type=mime_type,
            project_id=inspection.project_id,
            inspection_id=inspection_id,
            location_hint=location_hint,
        )
        image: Image = result.image
        if self._inspections.artifact_exists(
            inspection_id, image.sha256, "photograph"
        ):
            raise DuplicateArtifactError(
                "This photograph has already been uploaded to this inspection."
            )

        self._storage.save_bytes(image.storage_key, file_bytes)
        self._inspections.add_image(image, [result.observation])
        self._invalidate_findings(inspection_id)
        return result

    # ----------------------------------------------------------------- analysis

    def analyze(self, inspection_id: str) -> InspectionReport:
        self.get_inspection(inspection_id)
        self._inspections.set_status(inspection_id, InspectionStatus.PROCESSING)
        try:
            observations = self._inspections.observations(inspection_id)
            result = reconcile_observations(inspection_id, observations)
            self._inspections.replace_findings(inspection_id, result.findings)
        except Exception as exc:
            self._inspections.set_status(
                inspection_id,
                InspectionStatus.FAILED,
                error_message=f"Analysis failed: {type(exc).__name__}",
            )
            raise

        reviews = self._inspections.reviews(inspection_id)
        status = derive_inspection_status(result.findings, reviews)
        self._inspections.set_status(
            inspection_id,
            status,
            completed_at=utc_now() if status == InspectionStatus.COMPLETED else None,
        )
        return self.get_report(inspection_id)

    def get_report(self, inspection_id: str) -> InspectionReport:
        inspection = self.get_inspection(inspection_id)
        return InspectionReport(
            inspection_id=inspection.inspection_id,
            project_id=inspection.project_id,
            title=inspection.title,
            status=inspection.status,
            purchase_order_ref=inspection.purchase_order_ref,
            summary=InspectionSummary.from_findings(inspection.findings),
            findings=inspection.findings,
            reviews=inspection.reviews,
        )

    # ------------------------------------------------------------------- review

    def submit_review(
        self,
        inspection_id: str,
        finding_id: str,
        *,
        reviewer_id: str,
        decision: ReviewDecision,
        rationale: str | None = None,
        override_value: str | None = None,
    ) -> HumanReview:
        inspection = self.get_inspection(inspection_id)
        if not any(
            finding.finding_id == finding_id for finding in inspection.findings
        ):
            raise FindingNotFoundError(
                f"Finding '{finding_id}' does not belong to inspection '{inspection_id}'."
            )

        review = HumanReview(
            inspection_id=inspection_id,
            finding_id=finding_id,
            reviewer_id=reviewer_id,
            decision=decision,
            rationale=rationale,
            override_value=override_value,
        )
        self._inspections.add_review(review)

        reviews = self._inspections.reviews(inspection_id)
        status = derive_inspection_status(inspection.findings, reviews)
        self._inspections.set_status(
            inspection_id,
            status,
            completed_at=utc_now() if status == InspectionStatus.COMPLETED else None,
        )
        return review

    # -------------------------------------------------------------------- helper

    def _provider(self) -> AIProvider:
        try:
            return self._provider_factory()
        except ProviderUnavailableError:
            raise
        except Exception as exc:  # pragma: no cover - defensive boundary
            raise ProviderUnavailableError(
                f"AI provider could not be initialized: {type(exc).__name__}"
            ) from exc

    def _invalidate_findings(self, inspection_id: str) -> None:
        """Drop stale findings/reviews and return the inspection to pending."""
        self._inspections.replace_findings(inspection_id, [])
        self._inspections.set_status(inspection_id, InspectionStatus.PENDING)
