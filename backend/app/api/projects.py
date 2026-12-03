"""Project management API endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import build_workflow, get_session, get_storage
from app.core.config import Settings, get_settings
from app.schemas import Project
from app.schemas.api import ProjectCreate
from app.services.inspections import DuplicateProjectCodeError, ProjectNotFoundError
from app.services.storage import FileStorage

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.post("", response_model=Project, status_code=201, summary="Create a project")
def create_project(
    payload: ProjectCreate,
    session: Annotated[Session, Depends(get_session)],
    storage: Annotated[FileStorage, Depends(get_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Project:
    workflow = build_workflow(session, storage, settings)
    try:
        return workflow.create_project(**payload.model_dump())
    except DuplicateProjectCodeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("", response_model=list[Project], summary="List projects")
def list_projects(
    session: Annotated[Session, Depends(get_session)],
    storage: Annotated[FileStorage, Depends(get_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[Project]:
    return build_workflow(session, storage, settings).list_projects()


@router.get("/{project_id}", response_model=Project, summary="Get a project")
def get_project(
    project_id: str,
    session: Annotated[Session, Depends(get_session)],
    storage: Annotated[FileStorage, Depends(get_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Project:
    workflow = build_workflow(session, storage, settings)
    try:
        return workflow.get_project(project_id)
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
