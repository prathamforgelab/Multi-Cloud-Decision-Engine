"""Official Vercel Blob protocol helpers: short-lived client tokens, SSRF-safe download, and cleanup."""

import base64
import hashlib
import hmac
import json
import logging
import os
import posixpath
import re
import time
from typing import Literal
from urllib.parse import urlparse

import httpx

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import sanitize_log_text

logger = logging.getLogger(__name__)

VERCEL_BLOB_API_VERSION = "13"
ALLOWED_ZIP_CONTENT_TYPES = [
    "application/zip",
    "application/x-zip-compressed",
    "application/octet-stream",
]
_STORE_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def parse_store_id_from_rw_token(token: str) -> str:
    """Extract and validate the Blob store ID from a vercel_blob_rw_<storeId>_<secret> token."""
    cleaned = token.strip()
    if not cleaned.startswith("vercel_blob_rw_"):
        raise AppError(
            "BLOB_CONFIGURATION_INVALID",
            "Configured BLOB_READ_WRITE_TOKEN is invalid.",
            status_code=503,
        )
    parts = cleaned.split("_")
    store_id = parts[3] if len(parts) >= 5 else ""
    if not store_id or not _STORE_ID_RE.match(store_id):
        raise AppError(
            "BLOB_CONFIGURATION_INVALID",
            "Configured BLOB_READ_WRITE_TOKEN is missing a valid store identifier.",
            status_code=503,
        )
    return store_id


def sanitize_zip_filename(filename: str) -> str:
    """Normalize an uploaded archive filename safely without path components."""
    base = posixpath.basename(filename.replace("\\", "/")).strip()
    if not base or not base.lower().endswith(".zip"):
        raise AppError(
            "INVALID_FILE_TYPE",
            "Only .zip archives are accepted for Blob upload.",
            status_code=400,
        )
    stem = _SAFE_FILENAME_RE.sub("_", base[:-4]).strip("._") or "archive"
    return f"{stem[:80]}.zip"


def build_scoped_blob_pathname(user_id: str, project_id: str, upload_id: str, filename: str) -> str:
    """Create a deterministic, user- and project-scoped pathname inside Vercel Blob."""
    safe_name = sanitize_zip_filename(filename)
    return f"mcde-uploads/{user_id}/{project_id}/{upload_id}/{safe_name}"


def build_canonical_blob_url(
    store_id: str,
    pathname: str,
    access_mode: Literal["private", "public"],
) -> str:
    """Construct the canonical Vercel Blob object URL for the configured store."""
    clean_path = pathname.lstrip("/")
    return f"https://{store_id}.{access_mode}.blob.vercel-storage.com/{clean_path}"


def validate_blob_url_for_upload(
    *,
    blob_url: str,
    expected_pathname: str,
    store_id: str,
    access_mode: Literal["private", "public"],
) -> str:
    """Strictly verify a Blob URL belongs to the configured store and authorized pathname (SSRF guard)."""
    parsed = urlparse(blob_url.strip())
    expected_host = f"{store_id}.{access_mode}.blob.vercel-storage.com".lower()
    if (
        parsed.scheme != "https"
        or parsed.username
        or parsed.password
        or parsed.port is not None
        or parsed.query
        or parsed.fragment
        or (parsed.hostname or "").lower() != expected_host
        or parsed.path.lstrip("/") != expected_pathname.lstrip("/")
    ):
        raise AppError(
            "INVALID_BLOB_URL",
            "Submitted Blob URL does not match the authorized Vercel Blob store or upload pathname.",
            status_code=400,
        )
    return build_canonical_blob_url(store_id, expected_pathname, access_mode)


def generate_client_upload_token(
    *,
    settings: Settings,
    pathname: str,
    max_size_bytes: int,
    allowed_content_types: list[str] | None = None,
) -> str:
    """Generate an HMAC-signed, short-lived client token compatible with @vercel/blob/client."""
    rw_token = (settings.blob_read_write_token or "").strip()
    store_id = parse_store_id_from_rw_token(rw_token)
    valid_until_ms = int((time.time() + max(30, settings.blob_token_ttl_seconds)) * 1000)

    payload_obj = {
        "pathname": pathname,
        "validUntil": valid_until_ms,
        "maximumSizeInBytes": max_size_bytes,
        "allowedContentTypes": allowed_content_types or ALLOWED_ZIP_CONTENT_TYPES,
        "addRandomSuffix": False,
        "allowOverwrite": False,
    }
    payload_json = json.dumps(payload_obj, separators=(",", ":"))
    encoded_payload = base64.b64encode(payload_json.encode("utf-8")).decode("ascii")
    signature_hex = hmac.new(
        rw_token.encode("utf-8"),
        encoded_payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    wrapped = base64.b64encode(f"{signature_hex}.{encoded_payload}".encode("utf-8")).decode("ascii")
    return f"vercel_blob_client_{store_id}_{wrapped}"


def _blob_api_base_url() -> str:
    return (os.environ.get("VERCEL_BLOB_API_URL") or "https://vercel.com/api/blob").rstrip("/")


def download_verified_blob_bytes(
    *,
    canonical_url: str,
    settings: Settings,
    max_bytes: int,
) -> bytes:
    """Stream-download a verified Vercel Blob archive with strict size caps and no redirects."""
    rw_token = (settings.blob_read_write_token or "").strip()
    headers = {"Authorization": f"Bearer {rw_token}"} if rw_token else {}
    buf = bytearray()

    try:
        with httpx.Client(timeout=15.0, follow_redirects=False) as client:
            with client.stream("GET", canonical_url, headers=headers) as resp:
                if resp.status_code == 404:
                    raise AppError(
                        "BLOB_OBJECT_NOT_FOUND",
                        "Uploaded archive was not found in Vercel Blob storage. Retry the upload.",
                        status_code=404,
                    )
                if resp.status_code in {401, 403}:
                    raise AppError(
                        "BLOB_ACCESS_DENIED",
                        "Backend could not read the uploaded archive from Vercel Blob. Verify BLOB_ACCESS_MODE and BLOB_READ_WRITE_TOKEN.",
                        status_code=502,
                    )
                if 300 <= resp.status_code < 400:
                    raise AppError(
                        "INVALID_BLOB_RESPONSE",
                        "Unexpected redirect received from storage endpoint.",
                        status_code=502,
                    )
                resp.raise_for_status()

                content_length = resp.headers.get("content-length")
                if content_length and content_length.isdigit() and int(content_length) > max_bytes:
                    raise AppError(
                        "ARCHIVE_TOO_LARGE",
                        f"Uploaded Blob archive exceeds the {settings.max_zip_mb_local} MB limit.",
                        status_code=413,
                    )

                for chunk in resp.iter_bytes(chunk_size=65_536):
                    if len(buf) + len(chunk) > max_bytes:
                        raise AppError(
                            "ARCHIVE_TOO_LARGE",
                            f"Uploaded Blob archive exceeds the {settings.max_zip_mb_local} MB limit.",
                            status_code=413,
                        )
                    buf.extend(chunk)
    except AppError:
        raise
    except httpx.HTTPError as exc:
        raise AppError(
            "BLOB_DOWNLOAD_FAILED",
            f"Unable to fetch uploaded archive from Vercel Blob ({exc.__class__.__name__}).",
            status_code=502,
        ) from exc

    return bytes(buf)


def delete_blob_object(blob_url: str, settings: Settings) -> bool:
    """Delete a temporary archive object from Vercel Blob storage via the Blob API."""
    rw_token = (settings.blob_read_write_token or "").strip()
    if not rw_token or not blob_url:
        return False

    try:
        store_id = parse_store_id_from_rw_token(rw_token)
        endpoint = f"{_blob_api_base_url()}/delete"
        headers = {
            "authorization": f"Bearer {rw_token}",
            "x-api-version": VERCEL_BLOB_API_VERSION,
            "x-vercel-blob-store-id": store_id,
            "content-type": "application/json",
        }
        with httpx.Client(timeout=8.0, follow_redirects=False) as client:
            resp = client.post(endpoint, headers=headers, json={"urls": [blob_url]})
            return 200 <= resp.status_code < 300
    except Exception as exc:
        logger.warning(
            "Temporary Vercel Blob deletion failed (%s: %s)",
            exc.__class__.__name__,
            sanitize_log_text(str(exc)),
        )
        return False
