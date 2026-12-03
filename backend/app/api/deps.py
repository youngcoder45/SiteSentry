"""FastAPI dependencies for persistence, storage, and the inspection workflow."""

from collections.abc import Iterator
from functools import partial
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.ai.providers.factory import get_ai_provider
from app.core.config import Settings, get_settings
from app.repositories.database import Database
from app.repositories.inspections import InspectionRepository
from app.repositories.projects import ProjectRepository
from app.services.documents.ocr import OCRBackend, TesseractOCRBackend
from app.services.inspections import InspectionWorkflowService
from app.services.storage import FileStorage

_DATABASES: dict[str, Database] = {}


def get_database(settings: Annotated[Settings, Depends(get_settings)]) -> Database:
    """Return the process-wide database for the configured URL."""
    database = _DATABASES.get(settings.database_url)
    if database is None:
        database = Database(settings.database_url)
        _DATABASES[settings.database_url] = database
    return database


def get_session(
    database: Annotated[Database, Depends(get_database)],
) -> Iterator[Session]:
    """Provide a request-scoped session with the schema ensured."""
    database.ensure_schema()
    with database.session() as session:
        yield session


def get_storage(settings: Annotated[Settings, Depends(get_settings)]) -> FileStorage:
    return FileStorage(settings.storage_dir)


def provide_ocr_backend() -> OCRBackend:
    """Dependency seam so tests can inject a deterministic OCR backend."""
    return TesseractOCRBackend()


def build_workflow(
    session: Session,
    storage: FileStorage,
    settings: Settings,
    ocr_backend: OCRBackend | None = None,
) -> InspectionWorkflowService:
    """Construct the workflow service for one request."""
    return InspectionWorkflowService(
        project_repository=ProjectRepository(session),
        inspection_repository=InspectionRepository(session),
        storage=storage,
        provider_factory=partial(get_ai_provider, settings),
        ocr_backend=ocr_backend,
        max_upload_size_mb=settings.max_upload_size_mb,
    )


def clear_database_cache() -> None:
    """Dispose cached engines (used by tests to simulate a backend restart)."""
    for database in list(_DATABASES.values()):
        database.dispose()
    _DATABASES.clear()
