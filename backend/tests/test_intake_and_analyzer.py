"""Unit and integration tests for ZIP/GitHub intake, path traversal defense, limits, and secret redaction."""

import io
import stat
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.errors import AppError
from app.services.analyzer import analyze_files, redact_secrets
from app.services.intake import inspect_zip_bytes


def test_secret_redaction_strips_credentials_keys_and_tokens() -> None:
    raw = (
        'const db = "postgres://admin:SuperSecretPass99@db.example.com:5432/prod";\n'
        'const aws = "AKIAIOSFODNN7EXAMPLE";\n'
        'const gh = "ghp_1234567890abcdefghijklmnopqr";\n'
        'JWT_SECRET="my-very-secret-jwt-value"\n'
        "-----BEGIN RSA PRIVATE KEY-----\nMIIEpAIBAAKCAQEA...\n-----END RSA PRIVATE KEY-----"
    )
    sanitized = redact_secrets(raw)
    assert "SuperSecretPass99" not in sanitized
    assert "AKIAIOSFODNN7EXAMPLE" not in sanitized
    assert "ghp_1234567890abcdefghijklmnopqr" not in sanitized
    assert "my-very-secret-jwt-value" not in sanitized
    assert "MIIEpAIBAAKCAQEA" not in sanitized
    assert "[REDACTED_CREDENTIALS]" in sanitized
    assert "[REDACTED_AWS_KEY]" in sanitized
    assert "[REDACTED_GITHUB_TOKEN]" in sanitized
    assert "[REDACTED_SECRET]" in sanitized
    assert "[REDACTED_PRIVATE_KEY]" in sanitized


def test_static_analyzer_detects_capabilities_without_execution() -> None:
    files = {
        "requirements.txt": "fastapi==0.115.0\nsqlalchemy==2.0.36\nboto3==1.35.0\n",
        "main.py": 'from fastapi import FastAPI\napp = FastAPI()\nJWT_SECRET="topsecretvalue123"\n',
    }
    result = analyze_files(files)
    assert result["codeExecuted"] is False
    assert "compute" in result["inferredCapabilities"]
    assert "relational-database" in result["inferredCapabilities"]
    assert "object-storage" in result["inferredCapabilities"]
    for f in result["findings"]:
        assert "topsecretvalue123" not in f.evidence_excerpt_sanitized


def test_zip_rejects_path_traversal_and_absolute_paths() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../escape.txt", "evil")
    with pytest.raises(AppError) as exc_info:
        inspect_zip_bytes(buf.getvalue(), Settings())
    assert exc_info.value.code == "ZIP_PATH_TRAVERSAL_REJECTED"

    buf_abs = io.BytesIO()
    with zipfile.ZipFile(buf_abs, "w") as zf:
        zf.writestr("/etc/passwd", "root:x:0:0")
    with pytest.raises(AppError) as exc_abs:
        inspect_zip_bytes(buf_abs.getvalue(), Settings())
    assert exc_abs.value.code == "ZIP_PATH_TRAVERSAL_REJECTED"


def test_zip_ignores_symlinks_and_nested_archives() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("package.json", '{"dependencies": {"express": "^4.19.0", "pg": "^8.11.0"}}')
        zf.writestr("nested/bundle.zip", b"PK\x03\x04fake-nested-zip")
        symlink_info = zipfile.ZipInfo("link_to_secret")
        symlink_info.create_system = 3
        symlink_info.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(symlink_info, "/etc/shadow")

    res = inspect_zip_bytes(buf.getvalue(), Settings())
    assert "package.json" in res["inspectedFiles"]
    assert "nested/bundle.zip" not in res["inspectedFiles"]
    assert "link_to_secret" not in res["inspectedFiles"]
    statuses = {entry["path"]: entry["status"] for entry in res["inventory"]}
    assert statuses["nested/bundle.zip"] == "ignored"
    assert statuses["link_to_secret"] == "ignored"


def test_zip_enforces_size_and_file_count_limits() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("package.json", '{"dependencies": {"express": "1.0.0"}}')
    small_settings = Settings(max_zip_files=0)
    with pytest.raises(AppError) as exc_files:
        inspect_zip_bytes(buf.getvalue(), small_settings)
    assert exc_files.value.code == "TOO_MANY_FILES"

    tiny_settings = Settings(max_zip_mb_local=0)
    with pytest.raises(AppError) as exc_size:
        inspect_zip_bytes(buf.getvalue(), tiny_settings)
    assert exc_size.value.code == "ARCHIVE_TOO_LARGE"


def test_zip_and_github_upload_endpoints(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    proj = client.post(
        "/v1/projects",
        json={"name": "Zip Upload Test", "description": "Testing ZIP route", "inputType": "zip"},
        headers=auth_headers,
    )
    assert proj.status_code == 201
    pid = proj.json()["projectId"]

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("package.json", '{"dependencies": {"express": "^4.19.2", "pg": "^8.12.0"}}')
    upload = client.post(
        f"/v1/projects/{pid}/imports/zip",
        files={"file": ("sample-app.zip", buf.getvalue(), "application/zip")},
        headers=auth_headers,
    )
    assert upload.status_code == 200
    assert len(upload.json()["analysisRun"]["findings"]) >= 2

    # Built-in sample GitHub mode requires no token
    gh = client.post(
        f"/v1/projects/{pid}/imports/github",
        json={"mode": "sample", "branch": "main"},
        headers=auth_headers,
    )
    assert gh.status_code == 200
    assert gh.json()["source"]["kind"] == "github"
