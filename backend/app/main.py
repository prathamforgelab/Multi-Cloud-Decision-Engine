"""FastAPI application entrypoint for Multi-Cloud Decision Engine."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.db.base import get_engine_and_sessionmaker
from app.db.migrations import ensure_initialized
from app.routers import architectures, artifacts, catalogue, health, projects, uploads


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize database schema and reference catalogue cleanly when DB is configured."""
    settings = get_settings()
    engine, factory, _dialect = get_engine_and_sessionmaker(settings)
    if engine is not None and factory is not None:
        try:
            ensure_initialized(engine, factory)
        except Exception:
            # Allow /health to remain responsive and report degraded DB status cleanly.
            pass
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
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    app.include_router(health.router)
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
