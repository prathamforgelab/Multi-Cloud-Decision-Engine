"""Project intake gateway for Sample, read-only GitHub, safe ZIP, and Manual modes."""

import hashlib
import io
import posixpath
import re
import stat
from typing import Any, Optional
from urllib.parse import quote
import zipfile
import zlib
from pathlib import PurePosixPath

import httpx

from app.core.config import Settings
from app.core.errors import AppError

ALLOWED_TEXT_FILENAMES = {
    "package.json",
    "package-lock.json",
    "requirements.txt",
    "pyproject.toml",
    "dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    "go.mod",
    "pom.xml",
    "build.gradle",
    "schema.prisma",
    "nginx.conf",
    "vercel.json",
    ".env.example",
    "readme.md",
}

ALLOWED_TEXT_EXTENSIONS = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".json",
    ".yml",
    ".yaml",
    ".toml",
    ".sql",
    ".md",
    ".go",
    ".java",
    ".tf",
    ".conf",
    ".txt",
}

NESTED_ARCHIVE_EXTENSIONS = {
    ".zip",
    ".tar",
    ".gz",
    ".tgz",
    ".bz2",
    ".xz",
    ".7z",
    ".rar",
    ".jar",
    ".war",
    ".ear",
}

IGNORED_DIRS = {
    "node_modules",
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    ".next",
    ".pytest_cache",
}

GITHUB_REPO_RE = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)
GITHUB_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,119}$")


def _is_allowlisted_text_path(rel_path: str) -> bool:
    name = posixpath.basename(rel_path).lower()
    if name in ALLOWED_TEXT_FILENAMES:
        return True
    ext = posixpath.splitext(name)[1].lower()
    return ext in ALLOWED_TEXT_EXTENSIONS


def _is_ignored_dir_path(rel_path: str) -> bool:
    parts = PurePosixPath(rel_path).parts
    return any(part in IGNORED_DIRS for part in parts[:-1])


def _is_traversal_or_unsafe_path(raw_name: str) -> bool:
    if not raw_name or "\x00" in raw_name or any(ord(ch) < 32 for ch in raw_name):
        return True
    normalized_slashes = raw_name.replace("\\", "/")
    if normalized_slashes.startswith("/") or re.match(r"^[A-Za-z]:", normalized_slashes):
        return True
    parts = [p for p in normalized_slashes.split("/") if p not in ("", ".")]
    return any(part == ".." for part in parts)


def _is_symlink_info(info: zipfile.ZipInfo) -> bool:
    unix_mode = (info.external_attr >> 16) & 0o170000
    return stat.S_ISLNK(unix_mode)


def _is_special_file(info: zipfile.ZipInfo) -> bool:
    unix_mode = (info.external_attr >> 16) & 0o170000
    if unix_mode == 0:
        return False
    return not (stat.S_ISREG(unix_mode) or stat.S_ISDIR(unix_mode))


def inspect_zip_bytes(
    raw_bytes: bytes,
    settings: Settings,
    *,
    max_compressed_bytes: Optional[int] = None,
) -> dict[str, Any]:
    """Validate and safely inspect an uploaded ZIP archive in memory without executing code.

    Enforces:
    - Compressed size limit (50 MB local / Blob-backed; 4.0 MB direct serverless multipart cap)
    - Max file count (5,000)
    - Max expanded size (200 MB, verified during decompression to prevent ZIP bombs / spoofed headers)
    - Encrypted / corrupt / unsupported archive rejection
    - Path traversal rejection (absolute paths, drive letters, `..`, control bytes)
    - Symlink and special file ignoring
    - No recursive expansion of nested archives
    - Allowlisted text/manifest inspection capped at 1 MB per file
    """
    max_compressed = (
        max_compressed_bytes
        if max_compressed_bytes is not None
        else settings.effective_max_direct_zip_bytes
    )
    limit_mb = max_compressed / (1024 * 1024)
    if len(raw_bytes) == 0:
        raise AppError("EMPTY_ARCHIVE", "Uploaded ZIP file is empty.", status_code=400)
    if len(raw_bytes) > max_compressed:
        limit_label = f"{limit_mb:g} MB"
        raise AppError(
            "ARCHIVE_TOO_LARGE",
            (
                f"Uploaded ZIP ({len(raw_bytes) / (1024 * 1024):.2f} MB) exceeds the "
                f"current upload limit of {limit_label}."
            ),
            status_code=413,
            details={"maxDirectUploadMB": round(limit_mb, 2)},
        )

    archive_hash = hashlib.sha256(raw_bytes).hexdigest()
    max_expanded_bytes = settings.max_zip_expanded_mb * 1024 * 1024
    # Reject grossly inflated central-directory uncompressed totals before decompressing entries.
    max_declared_total_bytes = max_expanded_bytes * 5

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes), mode="r")
    except zipfile.BadZipFile as exc:
        raise AppError("INVALID_ARCHIVE", "Uploaded file is not a valid ZIP archive.", status_code=400) from exc

    inventory: list[dict[str, Any]] = []
    inspected_files: dict[str, str] = {}
    total_expanded = 0
    total_declared_size = 0
    file_entries = 0
    ignored_symlinks = 0
    ignored_nested = 0

    with zf:
        infos = zf.infolist()
        if len(infos) > settings.max_zip_files:
            raise AppError(
                "TOO_MANY_FILES",
                f"Archive contains {len(infos)} entries, exceeding the {settings.max_zip_files} file safety limit.",
                status_code=400,
            )

        for info in infos:
            raw_name = info.filename
            if _is_traversal_or_unsafe_path(raw_name):
                raise AppError(
                    "ZIP_PATH_TRAVERSAL_REJECTED",
                    f"Archive entry '{raw_name}' was rejected due to unsafe absolute or traversal path.",
                    status_code=400,
                    details={"rejectedPath": raw_name},
                )

            if info.is_dir():
                continue

            if info.flag_bits & 0x1:
                raise AppError(
                    "ENCRYPTED_ARCHIVE_REJECTED",
                    "Encrypted ZIP entries are not supported for static safety inspection.",
                    status_code=400,
                )

            total_declared_size += max(0, info.file_size)
            if total_declared_size > max_declared_total_bytes:
                raise AppError(
                    "ARCHIVE_EXPANDED_TOO_LARGE",
                    f"Archive declared uncompressed size exceeds safety ceiling ({max_declared_total_bytes // (1024 * 1024)} MB).",
                    status_code=400,
                )

            file_entries += 1
            if file_entries > settings.max_zip_files:
                raise AppError(
                    "TOO_MANY_FILES",
                    f"Archive exceeds maximum {settings.max_zip_files} files.",
                    status_code=400,
                )

            clean_path = posixpath.normpath(raw_name.replace("\\", "/")).lstrip("./")

            if _is_symlink_info(info) or _is_special_file(info):
                ignored_symlinks += 1
                inventory.append(
                    {
                        "path": clean_path,
                        "sizeBytes": info.file_size,
                        "status": "ignored",
                        "reason": "Symlink or special file ignored for safety",
                    }
                )
                continue

            ext = posixpath.splitext(clean_path)[1].lower()
            if ext in NESTED_ARCHIVE_EXTENSIONS:
                ignored_nested += 1
                inventory.append(
                    {
                        "path": clean_path,
                        "sizeBytes": info.file_size,
                        "status": "ignored",
                        "reason": "Nested archive expansion disabled",
                    }
                )
                continue

            if _is_ignored_dir_path(clean_path):
                inventory.append(
                    {
                        "path": clean_path,
                        "sizeBytes": info.file_size,
                        "status": "ignored",
                        "reason": "Vendor, VCS, or build directory skipped",
                    }
                )
                continue

            if not _is_allowlisted_text_path(clean_path):
                inventory.append(
                    {
                        "path": clean_path,
                        "sizeBytes": info.file_size,
                        "status": "ignored",
                        "reason": "File type outside static text/manifest allowlist",
                    }
                )
                continue

            if info.file_size > settings.max_inspected_file_bytes:
                inventory.append(
                    {
                        "path": clean_path,
                        "sizeBytes": info.file_size,
                        "status": "ignored",
                        "reason": f"Exceeds {settings.max_inspected_file_bytes // 1024} KB per-file inspection cap",
                    }
                )
                continue

            # Stream bounded bytes rather than extracting to disk, checking actual expanded size.
            try:
                with zf.open(info, "r") as handle:
                    chunk = handle.read(settings.max_inspected_file_bytes + 1)
            except (RuntimeError, NotImplementedError, zipfile.BadZipFile, zlib.error, EOFError) as exc:
                raise AppError(
                    "INVALID_ARCHIVE",
                    f"Archive entry '{clean_path}' is corrupt, encrypted, or uses unsupported compression.",
                    status_code=400,
                ) from exc

            # Detect extreme compression bombs on individual entries
            if len(chunk) > settings.max_inspected_file_bytes:
                inventory.append(
                    {
                        "path": clean_path,
                        "sizeBytes": len(chunk),
                        "status": "ignored",
                        "reason": "Actual uncompressed size exceeded 1 MB per-file inspection cap",
                    }
                )
                continue

            total_expanded += len(chunk)
            if total_expanded > max_expanded_bytes:
                raise AppError(
                    "ARCHIVE_EXPANDED_TOO_LARGE",
                    f"Expanded inspected content exceeds {settings.max_zip_expanded_mb} MB limit.",
                    status_code=400,
                )

            try:
                decoded = chunk.decode("utf-8")
            except UnicodeDecodeError:
                inventory.append(
                    {
                        "path": clean_path,
                        "sizeBytes": len(chunk),
                        "status": "ignored",
                        "reason": "Non-UTF8 / binary content skipped",
                    }
                )
                continue

            inspected_files[clean_path] = decoded
            inventory.append(
                {
                    "path": clean_path,
                    "sizeBytes": len(chunk),
                    "status": "inspected",
                    "reason": "Allowlisted manifest or source text inspected statically",
                }
            )

    safety_checks = [
        {
            "check": "archive_size_within_limit",
            "passed": True,
            "detail": f"Compressed size {len(raw_bytes) / 1024:.1f} KB within {limit_mb:g} MB cap.",
        },
        {
            "check": "path_traversal_check",
            "passed": True,
            "detail": "No absolute paths or '..' traversal sequences found.",
        },
        {
            "check": "symlinks_and_nested_archives",
            "passed": True,
            "detail": f"Ignored {ignored_symlinks} symlink/special entries and {ignored_nested} nested archives.",
        },
        {
            "check": "no_code_execution",
            "passed": True,
            "detail": "Inspected text manifests in memory only; no scripts or builds executed.",
        },
    ]

    return {
        "archiveHash": archive_hash,
        "byteSize": len(raw_bytes),
        "fileCount": file_entries,
        "inventory": inventory,
        "safetyChecks": safety_checks,
        "inspectedFiles": inspected_files,
    }


def fetch_github_readonly(
    repo_url: str,
    branch: str,
    token: Optional[str],
    settings: Settings,
) -> dict[str, Any]:
    """Perform bounded read-only GitHub repository manifest inspection."""
    match = GITHUB_REPO_RE.match(repo_url.strip())
    if not match:
        raise AppError(
            "INVALID_GITHUB_URL",
            "Provide a valid public HTTPS GitHub repository URL (https://github.com/owner/repo).",
            status_code=400,
        )
    clean_branch = branch.strip()
    if not GITHUB_BRANCH_RE.match(clean_branch) or ".." in clean_branch or clean_branch.endswith("/"):
        raise AppError(
            "INVALID_GITHUB_BRANCH",
            "Branch name contains invalid characters.",
            status_code=400,
        )

    owner, repo = match.group(1), match.group(2)
    encoded_branch = quote(clean_branch, safe="/")
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "MultiCloud-Decision-Engine-Demo/0.1",
    }
    effective_token = token or settings.github_readonly_token
    if effective_token:
        headers["Authorization"] = f"Bearer {effective_token.strip()}"

    tree_url = f"https://api.github.com/repos/{owner}/{repo}/git/trees/{encoded_branch}?recursive=1"
    try:
        with httpx.Client(timeout=8.0, follow_redirects=False) as client:
            resp = client.get(tree_url, headers=headers)
            if resp.status_code == 404:
                raise AppError(
                    "GITHUB_REPO_NOT_FOUND",
                    f"Repository '{owner}/{repo}' or branch '{clean_branch}' was not found or requires a read-only token.",
                    status_code=404,
                )
            if resp.status_code in {401, 403}:
                raise AppError(
                    "GITHUB_ACCESS_BLOCKED",
                    "GitHub API denied access or rate-limited the request. Use the bundled Sample Project or supply a narrow read-only token.",
                    status_code=403,
                )
            resp.raise_for_status()
            tree_payload = resp.json()

            tree_items = [item for item in tree_payload.get("tree", []) if item.get("type") == "blob"]
            if len(tree_items) > settings.max_zip_files:
                tree_items = tree_items[: settings.max_zip_files]

            inventory: list[dict[str, Any]] = []
            inspected_files: dict[str, str] = {}
            total_bytes = 0

            # Inspect up to 25 allowlisted manifests/source files per GitHub scan for speed and rate-limit safety.
            inspected_count = 0
            for item in tree_items:
                path = item.get("path", "")
                if _is_traversal_or_unsafe_path(path):
                    continue
                size = int(item.get("size", 0))
                if _is_ignored_dir_path(path):
                    inventory.append(
                        {"path": path, "sizeBytes": size, "status": "ignored", "reason": "Ignored directory"}
                    )
                    continue
                if not _is_allowlisted_text_path(path):
                    inventory.append(
                        {"path": path, "sizeBytes": size, "status": "ignored", "reason": "Outside allowlist"}
                    )
                    continue
                if size > settings.max_inspected_file_bytes or inspected_count >= 25:
                    reason = (
                        "Per-file 1 MB cap exceeded"
                        if size > settings.max_inspected_file_bytes
                        else "Read-only preview cap (25 files) reached"
                    )
                    inventory.append({"path": path, "sizeBytes": size, "status": "ignored", "reason": reason})
                    continue

                encoded_path = quote(path, safe="/")
                raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{encoded_branch}/{encoded_path}"
                buf = bytearray()
                with client.stream("GET", raw_url, headers=headers) as file_resp:
                    if file_resp.status_code != 200:
                        continue
                    for chunk in file_resp.iter_bytes(chunk_size=32_768):
                        remaining = settings.max_inspected_file_bytes - len(buf)
                        if remaining <= 0:
                            break
                        buf.extend(chunk[:remaining])
                text = buf.decode("utf-8", errors="replace")
                inspected_files[path] = text
                inspected_count += 1
                byte_len = len(buf)
                total_bytes += byte_len
                inventory.append(
                    {
                        "path": path,
                        "sizeBytes": byte_len,
                        "status": "inspected",
                        "reason": "Fetched read-only from GitHub raw API",
                    }
                )
    except AppError:
        raise
    except httpx.HTTPError as exc:
        raise AppError(
            "GITHUB_FETCH_FAILED",
            f"Unable to reach GitHub API ({exc.__class__.__name__}). Use the offline Sample Project or ZIP upload instead.",
            status_code=502,
        ) from exc

    return {
        "repoRef": f"{owner}/{repo}@{clean_branch}",
        "byteSize": total_bytes,
        "fileCount": len(tree_items),
        "inventory": inventory,
        "safetyChecks": [
            {
                "check": "readonly_github_scope",
                "passed": True,
                "detail": "Read-only metadata/file fetch; token (if any) was not persisted.",
            },
            {
                "check": "no_code_execution",
                "passed": True,
                "detail": "No clone hooks, npm install, or build commands executed.",
            },
        ],
        "inspectedFiles": inspected_files,
    }
