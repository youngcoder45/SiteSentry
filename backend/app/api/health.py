"""Health check endpoint."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.ai.providers.base import ProviderHealth, ProviderUnavailableError
from app.ai.providers.factory import get_ai_provider
from app.core.config import Settings, get_settings

router = APIRouter(tags=["system"])


class HealthResponse(BaseModel):
    """Response payload for GET /health."""

    status: str
    service: str
    version: str
    environment: str
    timestamp: datetime
    ai_provider: ProviderHealth


@router.get("/health", response_model=HealthResponse, summary="Service health check")
def health_check(settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
    """Verify the backend service is running and report provider readiness."""
    try:
        provider_health = get_ai_provider(settings).health_check()
    except ProviderUnavailableError as exc:
        provider_health = ProviderHealth(
            provider_name=settings.ai_provider,
            mode="unconfigured",
            ready=False,
            detail=str(exc),
        )

    return HealthResponse(
        status="ok",
        service=settings.sitesentry_app_name,
        version=settings.sitesentry_api_version,
        environment=settings.sitesentry_env,
        timestamp=datetime.now(UTC),
        ai_provider=provider_health,
    )
