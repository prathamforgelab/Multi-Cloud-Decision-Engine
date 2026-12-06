"""Health and runtime capability inspection routes."""

import shutil
from typing import Any

from fastapi import APIRouter

from app.core.config import get_settings
from app.db.base import check_database_health

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check() -> dict[str, Any]:
    """Return service health, database connectivity, and runtime capability flags."""
    settings = get_settings()
    db_status = check_database_health(settings)
    terraform_cli = shutil.which("terraform") is not None
    return {
        "status": "ok" if (not settings.is_serverless or db_status["connected"]) else "degraded",
        "service": settings.app_name,
        "title": settings.project_title,
        "version": settings.api_version,
        "environment": settings.vercel_env or settings.app_env,
        "serverless": settings.is_serverless,
        "database": db_status,
        "capabilities": {
            "terraformCliAvailable": terraform_cli,
            "terraformValidationMode": (
                "static_and_cli_fmt" if terraform_cli else "static_only"
            ),
            "directBlobUploadConfigured": settings.blob_upload_configured,
            "maxDirectZipUploadMB": settings.effective_max_direct_zip_mb,
            "githubTokenConfigured": bool(settings.github_readonly_token),
            "cloudDeploymentSupported": False,
        },
        "disclaimer": "Decision-support demo. No cloud resources are deployed.",
    }
