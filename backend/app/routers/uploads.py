"""Upload capabilities and direct-to-object-storage helper routes."""

from typing import Any

from fastapi import APIRouter

from app.core.config import get_settings
from app.core.errors import AppError

router = APIRouter(prefix="/v1/uploads", tags=["uploads"])


@router.get("/capabilities")
def get_upload_capabilities() -> dict[str, Any]:
    """Report direct ZIP upload limits and whether Vercel Blob direct upload is configured."""
    settings = get_settings()
    return {
        "isServerless": settings.is_serverless,
        "maxDirectZipMB": settings.effective_max_direct_zip_mb,
        "maxSynopsisTargetMB": settings.max_zip_mb_local,
        "maxExpandedMB": settings.max_zip_expanded_mb,
        "maxFiles": settings.max_zip_files,
        "maxInspectedFileBytes": settings.max_inspected_file_bytes,
        "directBlobUploadEnabled": settings.blob_upload_configured,
        "message": (
            "Vercel Blob direct upload is configured for archives above the serverless request cap."
            if settings.blob_upload_configured
            else (
                "Large direct uploads (> 4.5 MB) require Vercel Blob (BLOB_READ_WRITE_TOKEN) on serverless deployments. "
                "Small ZIPs and the built-in Sample Project work without Blob configuration."
                if settings.is_serverless
                else "Local development accepts ZIP uploads up to 50 MB directly; Blob storage is optional."
            )
        ),
    }


@router.post("/blob-token")
def issue_blob_upload_token() -> dict[str, Any]:
    """Inform clients whether scoped Vercel Blob direct upload is enabled."""
    settings = get_settings()
    if not settings.blob_upload_configured:
        raise AppError(
            "BLOB_NOT_CONFIGURED",
            (
                "Large ZIP upload via Vercel Blob is disabled because BLOB_READ_WRITE_TOKEN is not configured "
                "on the backend. Use a ZIP under 4.5 MB or load the bundled Sample Project."
            ),
            status_code=501,
            details={"maxDirectZipMB": settings.effective_max_direct_zip_mb},
        )
    return {
        "directBlobUploadEnabled": True,
        "maxArchiveMB": settings.max_zip_mb_local,
        "allowedContentTypes": ["application/zip", "application/x-zip-compressed"],
        "note": "Use server-signed short-lived client upload flow; never expose permanent tokens to the browser.",
    }
