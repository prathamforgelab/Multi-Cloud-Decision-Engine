"""FastAPI application entrypoint for Multi-Cloud Decision Engine."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.security import sanitize_log_text
from app.db.base import get_engine_and_sessionmaker
from app.db.migrations import ensure_initialized
from app.routers import architectures, artifacts, auth, catalogue, health, projects, uploads

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize database schema and reference catalogue cleanly when DB is configured."""
    settings = get_settings()
    engine, factory, dialect = get_engine_and_sessionmaker(settings)
    if engine is not None and factory is not None:
        try:
            ensure_initialized(engine, factory)
        except Exception as exc:
            # Log safely without secrets and allow /health to report degraded DB status cleanly.
            logger.error(
                "Database startup initialization failed (dialect=%s, source=%s, error=%s: %s)",
                dialect,
                settings.database_url_source,
                exc.__class__.__name__,
                sanitize_log_text(str(exc)),
            )
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.project_title,
        version=settings.api_version,
        description=(
            "Explainable rule-based multi-cloud decision-support API. "
            "Generates architecture recommendations, synchronized 2D/3D graphs, and review-only Terraform bundles. "
            "Does not execute imported code or deploy cloud resources."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept"],
        expose_headers=["Content-Disposition", "Retry-After"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.url.path.startswith(("/v1/auth", "/v1/projects", "/v1/uploads/blob")):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(uploads.router)
    app.include_router(catalogue.router)
    app.include_router(projects.router)
    app.include_router(architectures.router)
    app.include_router(artifacts.router)

    @app.get("/")
    def root_info() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "title": settings.project_title,
            "health": "/health",
            "docs": "/docs",
            "notice": "Decision-support demo. No cloud resources are deployed.",
        }

    return app


app = create_app()
