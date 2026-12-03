"""Repository for construction projects."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.repositories.models import ProjectRow
from app.schemas import Project


class ProjectRepository:
    """Persistence operations for project records."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, project: Project) -> Project:
        self._session.add(
            ProjectRow(
                project_id=project.project_id,
                code=project.code.upper(),
                name=project.name,
                payload=project.model_dump(mode="json"),
                created_at=project.created_at.replace(tzinfo=None),
            )
        )
        self._session.commit()
        return project

    def get(self, project_id: str) -> Project | None:
        row = self._session.get(ProjectRow, project_id)
        return Project.model_validate(row.payload) if row is not None else None

    def get_by_code(self, code: str) -> Project | None:
        row = self._session.scalars(
            select(ProjectRow).where(ProjectRow.code == code.upper())
        ).first()
        return Project.model_validate(row.payload) if row is not None else None

    def list(self) -> list[Project]:
        rows = self._session.scalars(
            select(ProjectRow).order_by(ProjectRow.created_at.desc())
        ).all()
        return [Project.model_validate(row.payload) for row in rows]
