"""FastAPI application entry point for SiteSentry."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.documents import router as documents_router
from app.api.health import router as health_router
from app.api.images import router as images_router
from app.api.inspections import router as inspections_router
from app.api.projects import router as projects_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application."""
    settings = get_settings()
    configure_logging(settings.sitesentry_log_level)

    app = FastAPI(
        title=settings.sitesentry_app_name,
        version=settings.sitesentry_api_version,
        description="Multimodal Construction Site Intelligence & Material Verification Agent",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(documents_router)
    app.include_router(images_router)
    app.include_router(projects_router)
    app.include_router(inspections_router)

    # Phase 7 will mount the MCP server entrypoint outside the HTTP app.
    return app


app = create_app()
