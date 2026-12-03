"""Repository for inspection aggregates and their child records."""

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.repositories.models import (
    ArtifactRow,
    FindingRow,
    InspectionRow,
    ObservationRow,
    ReviewRow,
)
from app.schemas import (
    Document,
    Finding,
    HumanReview,
    Image,
    Inspection,
    InspectionStatus,
    Observation,
    utc_now,
)


def _to_naive_utc(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(tzinfo=None)


def _to_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class InspectionRepository:
    """Persistence operations for the inspection aggregate.

    Child entities (observations, findings, reviews) are stored as validated JSON
    payloads keyed by inspection ID, while artifacts keep their own metadata columns.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    # ---------------------------------------------------------------- inspections

    def create(self, inspection: Inspection) -> Inspection:
        self._session.add(
            InspectionRow(
                inspection_id=inspection.inspection_id,
                project_id=inspection.project_id,
                title=inspection.title,
                purchase_order_ref=inspection.purchase_order_ref,
                status=inspection.status.value,
                error_message=inspection.error_message,
                created_at=_to_naive_utc(inspection.created_at),
                updated_at=_to_naive_utc(inspection.updated_at),
                completed_at=(
                    _to_naive_utc(inspection.completed_at)
                    if inspection.completed_at is not None
                    else None
                ),
            )
        )
        self._session.commit()
        return inspection

    def get(self, inspection_id: str) -> Inspection | None:
        row = self._session.get(InspectionRow, inspection_id)
        if row is None:
            return None
        return self._build(row)

    def list_for_project(self, project_id: str) -> list[Inspection]:
        rows = self._session.scalars(
            select(InspectionRow)
            .where(InspectionRow.project_id == project_id)
            .order_by(InspectionRow.created_at.desc())
        ).all()
        return [self._build(row) for row in rows]

    def list_all(self) -> list[Inspection]:
        rows = self._session.scalars(
            select(InspectionRow).order_by(InspectionRow.updated_at.desc())
        ).all()
        return [self._build(row) for row in rows]

    def set_status(
        self,
        inspection_id: str,
        status: InspectionStatus,
        *,
        error_message: str | None = None,
        completed_at: datetime | None = None,
    ) -> None:
        row = self._session.get(InspectionRow, inspection_id)
        if row is None:
            return
        row.status = status.value
        row.error_message = error_message
        row.completed_at = _to_naive_utc(completed_at) if completed_at else None
        row.updated_at = _to_naive_utc(utc_now())
        self._session.commit()

    # ----------------------------------------------------------------- artifacts

    def artifact_exists(self, inspection_id: str, sha256: str, kind: str) -> bool:
        statement = (
            select(ArtifactRow.artifact_id)
            .where(
                ArtifactRow.inspection_id == inspection_id,
                ArtifactRow.sha256 == sha256,
                ArtifactRow.kind == kind,
            )
            .limit(1)
        )
        return self._session.scalar(statement) is not None

    def add_document(
        self, document: Document, observations: Sequence[Observation]
    ) -> None:
        self._add_artifact(
            artifact_id=document.document_id,
            inspection_id=document.inspection_id or "",
            kind="document",
            sha256=document.sha256,
            storage_key=document.storage_key,
            payload=document,
            uploaded_at=document.uploaded_at,
            observations=observations,
        )

    def add_image(self, image: Image, observations: Sequence[Observation]) -> None:
        self._add_artifact(
            artifact_id=image.image_id,
            inspection_id=image.inspection_id or "",
            kind="photograph",
            sha256=image.sha256,
            storage_key=image.storage_key,
            payload=image,
            uploaded_at=image.uploaded_at,
            observations=observations,
        )

    def _add_artifact(
        self,
        *,
        artifact_id: str,
        inspection_id: str,
        kind: str,
        sha256: str,
        storage_key: str,
        payload: Document | Image,
        uploaded_at: datetime,
        observations: Sequence[Observation],
    ) -> None:
        self._session.add(
            ArtifactRow(
                artifact_id=artifact_id,
                inspection_id=inspection_id,
                kind=kind,
                sha256=sha256,
                storage_key=storage_key,
                payload=payload.model_dump(mode="json"),
                uploaded_at=_to_naive_utc(uploaded_at),
            )
        )
        for observation in observations:
            self._session.add(
                ObservationRow(
                    observation_id=observation.observation_id,
                    inspection_id=inspection_id,
                    source_id=observation.source_id,
                    source_type=observation.source_type.value,
                    payload=observation.model_dump(mode="json"),
                    created_at=_to_naive_utc(observation.created_at),
                )
            )
        self._session.commit()

    def documents(self, inspection_id: str) -> list[Document]:
        rows = self._session.scalars(
            select(ArtifactRow)
            .where(
                ArtifactRow.inspection_id == inspection_id,
                ArtifactRow.kind == "document",
            )
            .order_by(ArtifactRow.uploaded_at, ArtifactRow.artifact_id)
        ).all()
        return [Document.model_validate(row.payload) for row in rows]

    def images(self, inspection_id: str) -> list[Image]:
        rows = self._session.scalars(
            select(ArtifactRow)
            .where(
                ArtifactRow.inspection_id == inspection_id,
                ArtifactRow.kind == "photograph",
            )
            .order_by(ArtifactRow.uploaded_at, ArtifactRow.artifact_id)
        ).all()
        return [Image.model_validate(row.payload) for row in rows]

    # -------------------------------------------------------------- observations

    def observations(self, inspection_id: str) -> list[Observation]:
        rows = self._session.scalars(
            select(ObservationRow)
            .where(ObservationRow.inspection_id == inspection_id)
            .order_by(ObservationRow.created_at, ObservationRow.observation_id)
        ).all()
        return [Observation.model_validate(row.payload) for row in rows]

    # ------------------------------------------------------------------ findings

    def replace_findings(
        self, inspection_id: str, findings: Sequence[Finding]
    ) -> None:
        """Replace all findings and clear prior reviews for this inspection."""
        self._session.execute(
            delete(ReviewRow).where(ReviewRow.inspection_id == inspection_id)
        )
        self._session.execute(
            delete(FindingRow).where(FindingRow.inspection_id == inspection_id)
        )
        for finding in findings:
            self._session.add(
                FindingRow(
                    finding_id=finding.finding_id,
                    inspection_id=inspection_id,
                    finding_type=finding.finding_type.value,
                    attribute=finding.attribute,
                    certainty=finding.certainty.value,
                    severity=finding.severity.value,
                    requires_human_review=finding.requires_human_review,
                    payload=finding.model_dump(mode="json"),
                    created_at=_to_naive_utc(finding.created_at),
                )
            )
        self._session.commit()

    def findings(self, inspection_id: str) -> list[Finding]:
        rows = self._session.scalars(
            select(FindingRow)
            .where(FindingRow.inspection_id == inspection_id)
            .order_by(FindingRow.created_at, FindingRow.finding_id)
        ).all()
        return [Finding.model_validate(row.payload) for row in rows]

    # ------------------------------------------------------------------- reviews

    def add_review(self, review: HumanReview) -> None:
        self._session.add(
            ReviewRow(
                review_id=review.review_id,
                inspection_id=review.inspection_id,
                finding_id=review.finding_id,
                decision=review.decision.value,
                payload=review.model_dump(mode="json"),
                reviewed_at=_to_naive_utc(review.reviewed_at),
            )
        )
        self._session.commit()

    def reviews(self, inspection_id: str) -> list[HumanReview]:
        rows = self._session.scalars(
            select(ReviewRow)
            .where(ReviewRow.inspection_id == inspection_id)
            .order_by(ReviewRow.reviewed_at, ReviewRow.review_id)
        ).all()
        return [HumanReview.model_validate(row.payload) for row in rows]

    # --------------------------------------------------------------------- build

    def _build(self, row: InspectionRow) -> Inspection:
        documents = self.documents(row.inspection_id)
        images = self.images(row.inspection_id)
        return Inspection(
            inspection_id=row.inspection_id,
            project_id=row.project_id,
            title=row.title,
            purchase_order_ref=row.purchase_order_ref,
            status=InspectionStatus(row.status),
            document_ids=[document.document_id for document in documents],
            image_ids=[image.image_id for image in images],
            observations=self.observations(row.inspection_id),
            findings=self.findings(row.inspection_id),
            reviews=self.reviews(row.inspection_id),
            error_message=row.error_message,
            created_at=_to_utc(row.created_at),
            updated_at=_to_utc(row.updated_at),
            completed_at=_to_utc(row.completed_at) if row.completed_at else None,
        )
