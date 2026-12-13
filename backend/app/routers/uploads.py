"""Upload capabilities, scoped Vercel Blob direct upload authorization, and ingestion routes."""

from datetime import datetime, timedelta, timezone
import json
from typing import Any
import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import enforce_rate_limit
from app.db.base import get_db
from app.db.migrations import cleanup_expired_records
from app.db.models import PendingBlobUpload
from app.db.repository import get_project_detail, record_source_and_analysis, serialize_analysis_run
from app.schemas.domain import (
    BlobIngestRequest,
    BlobTokenExchangeRequest,
    BlobTokenExchangeResponse,
    BlobUploadInitRequest,
    BlobUploadInitResponse,
    ImportJobResponse,
)
from app.services.auth import AuthContext, as_utc, get_current_auth, get_owned_project_or_raise
from app.services.blob_storage import (
    ALLOWED_ZIP_CONTENT_TYPES,
    build_canonical_blob_url,
    build_scoped_blob_pathname,
    delete_blob_object,
    download_verified_blob_bytes,
    generate_client_upload_token,
    parse_store_id_from_rw_token,
    validate_blob_url_for_upload,
)
from app.services.intake import inspect_zip_bytes

router = APIRouter(prefix="/v1", tags=["uploads"])


@router.get("/uploads/capabilities")
def get_upload_capabilities() -> dict[str, Any]:
    """Report direct ZIP upload limits and whether Vercel Blob direct upload is configured."""
    settings = get_settings()
    return {
        "isServerless": settings.is_serverless,
        "vercelPayloadCapMB": settings.vercel_payload_cap_mb,
        "maxDirectZipMB": settings.effective_max_direct_zip_mb,
        "maxSynopsisTargetMB": settings.max_zip_mb_local,
        "maxExpandedMB": settings.max_zip_expanded_mb,
        "maxFiles": settings.max_zip_files,
        "maxInspectedFileBytes": settings.max_inspected_file_bytes,
        "directBlobUploadEnabled": settings.blob_upload_configured,
        "blobAccessMode": settings.blob_access_mode,
        "message": (
            f"Vercel Blob direct upload is enabled (up to {settings.max_zip_mb_local} MB) for archives "
            f"above the {settings.effective_max_direct_zip_mb:g} MB direct serverless multipart cap."
            if settings.blob_upload_configured
            else (
                f"Direct uploads on serverless deployments are capped at {settings.effective_max_direct_zip_mb:g} MB "
                f"(within Vercel's {settings.vercel_payload_cap_mb:g} MB request limit after multipart overhead). "
                "Larger ZIPs require BLOB_READ_WRITE_TOKEN; small ZIPs, GitHub import, and the Sample Project work without Blob."
                if settings.is_serverless
                else f"Local development accepts ZIP uploads up to {settings.max_zip_mb_local} MB directly; Blob storage is optional."
            )
        ),
    }


@router.post("/uploads/blob-token")
def legacy_blob_token_status(
    auth: AuthContext = Depends(get_current_auth),
) -> dict[str, Any]:
    """Authenticated status endpoint directing clients to project-scoped Blob upload endpoints."""
    settings = get_settings()
    if not settings.blob_upload_configured:
        raise AppError(
            "BLOB_NOT_CONFIGURED",
            (
                "Large ZIP upload via Vercel Blob is disabled because BLOB_READ_WRITE_TOKEN is not configured "
                f"on the backend. Use a ZIP under {settings.effective_max_direct_zip_mb:g} MB or load the bundled Sample Project."
            ),
            status_code=501,
            details={"maxDirectZipMB": settings.effective_max_direct_zip_mb},
        )
    raise AppError(
        "PROJECT_SCOPED_UPLOAD_REQUIRED",
        "Use /v1/projects/{projectId}/uploads/blob-init and /v1/projects/{projectId}/uploads/blob-token for scoped Blob uploads.",
        status_code=400,
    )


@router.post(
    "/projects/{project_id}/uploads/blob-init",
    response_model=BlobUploadInitResponse,
)
def init_project_blob_upload(
    project_id: str,
    payload: BlobUploadInitRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> BlobUploadInitResponse:
    """Validate ownership, archive type, and size, and reserve a scoped Vercel Blob pathname."""
    project = get_owned_project_or_raise(db, project_id, auth.user)
    settings = get_settings()
    enforce_rate_limit(
        request,
        bucket="blob_upload",
        limit=settings.write_rate_limit_per_minute,
        subject=auth.user.user_id,
        settings=settings,
    )
    if not settings.blob_upload_configured:
        raise AppError(
            "BLOB_NOT_CONFIGURED",
            (
                "Vercel Blob direct upload is not configured (BLOB_READ_WRITE_TOKEN missing). "
                f"Upload a ZIP <= {settings.effective_max_direct_zip_mb:g} MB directly or use the Sample Project."
            ),
            status_code=501,
            details={"maxDirectZipMB": settings.effective_max_direct_zip_mb},
        )

    max_bytes = settings.max_zip_mb_local * 1024 * 1024
    if payload.sizeBytes > max_bytes:
        raise AppError(
            "ARCHIVE_TOO_LARGE",
            f"Archive size exceeds maximum {settings.max_zip_mb_local} MB Blob upload cap.",
            status_code=413,
            details={"maxArchiveMB": settings.max_zip_mb_local},
        )

    normalized_ct = payload.contentType.split(";", 1)[0].strip().lower()
    if normalized_ct and normalized_ct not in ALLOWED_ZIP_CONTENT_TYPES:
        raise AppError(
            "INVALID_FILE_TYPE",
            "Only ZIP archive MIME types (application/zip) are permitted.",
            status_code=400,
        )

    store_id = parse_store_id_from_rw_token((settings.blob_read_write_token or "").strip())
    cleanup_expired_records(db, settings, delete_remote_blob_fn=delete_blob_object)

    upload_id = f"upl_{uuid.uuid4().hex[:14]}"
    pathname = build_scoped_blob_pathname(
        auth.user.user_id, project.project_id, upload_id, payload.filename
    )
    canonical_url = build_canonical_blob_url(store_id, pathname, settings.blob_access_mode)
    expires_at = datetime.now(timezone.utc) + timedelta(
        seconds=max(120, settings.blob_token_ttl_seconds * 2)
    )

    pending = PendingBlobUpload(
        upload_id=upload_id,
        user_id=auth.user.user_id,
        project_id=project.project_id,
        pathname=pathname,
        blob_url=canonical_url,
        expected_size_bytes=payload.sizeBytes,
        content_type=normalized_ct or "application/zip",
        status="pending",
        expires_at=expires_at,
    )
    db.add(pending)
    db.commit()

    return BlobUploadInitResponse(
        uploadId=upload_id,
        pathname=pathname,
        blobAccessMode=settings.blob_access_mode,
        maxArchiveBytes=max_bytes,
        expiresAt=expires_at,
    )


@router.post(
    "/projects/{project_id}/uploads/blob-token",
    response_model=BlobTokenExchangeResponse,
)
def exchange_project_blob_token(
    project_id: str,
    payload: BlobTokenExchangeRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> BlobTokenExchangeResponse:
    """Issue a short-lived, path-pinned Vercel Blob client token for @vercel/blob/client."""
    get_owned_project_or_raise(db, project_id, auth.user)
    settings = get_settings()
    enforce_rate_limit(
        request,
        bucket="blob_upload",
        limit=settings.write_rate_limit_per_minute,
        subject=auth.user.user_id,
        settings=settings,
    )
    if not settings.blob_upload_configured:
        raise AppError(
            "BLOB_NOT_CONFIGURED",
            "Vercel Blob direct upload is not configured on the backend.",
            status_code=501,
        )

    if not payload.payload.clientPayload:
        raise AppError(
            "MISSING_UPLOAD_SESSION",
            "clientPayload with authorized uploadId is required.",
            status_code=400,
        )
    try:
        client_meta = json.loads(payload.payload.clientPayload)
    except json.JSONDecodeError as exc:
        raise AppError("INVALID_CLIENT_PAYLOAD", "Malformed clientPayload JSON.", status_code=400) from exc

    upload_id = str(client_meta.get("uploadId", "")).strip()
    if not upload_id:
        raise AppError("MISSING_UPLOAD_SESSION", "Missing uploadId in clientPayload.", status_code=400)

    pending = db.get(PendingBlobUpload, upload_id)
    if pending is None or pending.project_id != project_id:
        raise AppError("UPLOAD_SESSION_NOT_FOUND", "Authorized Blob upload session not found.", status_code=404)
    if pending.user_id != auth.user.user_id:
        raise AppError("FORBIDDEN", "You do not own this upload session.", status_code=403)
    if pending.status != "pending":
        raise AppError("UPLOAD_SESSION_CLOSED", "Upload session is no longer active.", status_code=409)
    if as_utc(pending.expires_at) <= datetime.now(timezone.utc):
        pending.status = "expired"
        db.commit()
        raise AppError("UPLOAD_SESSION_EXPIRED", "Upload authorization expired; retry upload.", status_code=410)
    if payload.payload.pathname != pending.pathname:
        raise AppError(
            "PATHNAME_MISMATCH",
            "Requested Blob pathname does not match server-authorized upload path.",
            status_code=403,
        )

    client_token = generate_client_upload_token(
        settings=settings,
        pathname=pending.pathname,
        max_size_bytes=min(pending.expected_size_bytes, settings.max_zip_mb_local * 1024 * 1024),
        allowed_content_types=ALLOWED_ZIP_CONTENT_TYPES,
    )
    return BlobTokenExchangeResponse(clientToken=client_token)


@router.post(
    "/projects/{project_id}/uploads/blob-ingest",
    response_model=ImportJobResponse,
)
def ingest_project_blob_upload(
    project_id: str,
    payload: BlobIngestRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ImportJobResponse:
    """Verify uploaded Blob URL, run bounded ZIP safety/static analysis, and clean up temporary Blob."""
    project = get_owned_project_or_raise(db, project_id, auth.user)
    settings = get_settings()
    enforce_rate_limit(
        request,
        bucket="blob_upload",
        limit=settings.write_rate_limit_per_minute,
        subject=auth.user.user_id,
        settings=settings,
    )
    if not settings.blob_upload_configured:
        raise AppError(
            "BLOB_NOT_CONFIGURED",
            "Vercel Blob direct upload is not configured on the backend.",
            status_code=501,
        )

    pending = db.get(PendingBlobUpload, payload.uploadId)
    if pending is None or pending.project_id != project_id:
        raise AppError("UPLOAD_SESSION_NOT_FOUND", "Authorized Blob upload session not found.", status_code=404)
    if pending.user_id != auth.user.user_id:
        raise AppError("FORBIDDEN", "You do not own this upload session.", status_code=403)
    if pending.status != "pending":
        raise AppError("UPLOAD_SESSION_CLOSED", "This Blob upload has already been processed or closed.", status_code=409)
    if as_utc(pending.expires_at) <= datetime.now(timezone.utc):
        pending.status = "expired"
        db.commit()
        raise AppError("UPLOAD_SESSION_EXPIRED", "Upload authorization expired; retry upload.", status_code=410)
    if payload.pathname != pending.pathname:
        raise AppError("PATHNAME_MISMATCH", "Submitted pathname does not match authorized upload.", status_code=403)

    store_id = parse_store_id_from_rw_token((settings.blob_read_write_token or "").strip())
    canonical_url = validate_blob_url_for_upload(
        blob_url=payload.blobUrl,
        expected_pathname=pending.pathname,
        store_id=store_id,
        access_mode=settings.blob_access_mode,
    )

    pending.status = "processing"
    db.commit()

    max_blob_bytes = settings.max_zip_mb_local * 1024 * 1024
    try:
        raw_bytes = download_verified_blob_bytes(
            canonical_url=canonical_url,
            settings=settings,
            max_bytes=max_blob_bytes,
        )
        inspected = inspect_zip_bytes(
            raw_bytes,
            settings,
            max_compressed_bytes=max_blob_bytes,
        )
        project.input_type = "zip"
        filename = pending.pathname.rsplit("/", 1)[-1]
        source, run = record_source_and_analysis(
            db=db,
            project=project,
            kind="zip",
            inspected_files=inspected["inspectedFiles"],
            inventory=inspected["inventory"],
            safety_checks=inspected["safetyChecks"]
            + [
                {
                    "check": "vercel_blob_temporary_cleanup",
                    "passed": True,
                    "detail": "Verified store-scoped archive ingestion and scheduled immediate temporary Blob deletion.",
                }
            ],
            byte_size=inspected["byteSize"],
            file_count=inspected["fileCount"],
            repo_ref=filename,
            archive_hash=inspected["archiveHash"],
        )
        pending.status = "consumed"
        pending.consumed_at = datetime.now(timezone.utc)
        db.commit()
    except Exception:
        db.rollback()
        failed_row = db.get(PendingBlobUpload, payload.uploadId)
        if failed_row is not None and failed_row.status == "processing":
            failed_row.status = "failed"
            db.commit()
        raise
    finally:
        deleted = delete_blob_object(canonical_url, settings)
        refreshed = db.get(PendingBlobUpload, payload.uploadId)
        if refreshed is not None and deleted:
            refreshed.cleaned_at = datetime.now(timezone.utc)
            db.commit()

    detail = get_project_detail(db, project.project_id)
    return ImportJobResponse(
        jobId=f"job_{source.source_id}",
        projectId=project.project_id,
        status="completed",
        source=detail.latestSource,  # type: ignore[arg-type]
        analysisRun=serialize_analysis_run(db, run, source),
    )
