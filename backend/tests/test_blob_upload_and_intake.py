"""Tests for Vercel Blob direct uploads, SSRF defense, cleanup guarantees, ZIP bombs, and GitHub intake validation."""

import base64
import hashlib
import hmac
import io
import json
import zipfile

from fastapi.testclient import TestClient
import httpx
import pytest

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.rate_limit import reset_rate_limiter
from app.db.base import get_engine_and_sessionmaker, reset_engine_cache
from app.db.migrations import reset_initialization_cache
from app.db.models import PendingBlobUpload
from app.main import create_app
from app.services.blob_storage import validate_blob_url_for_upload
from app.services.intake import fetch_github_readonly, inspect_zip_bytes


def _sample_zip_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "package.json",
            '{"dependencies": {"express": "^4.19.2", "pg": "^8.12.0", "@aws-sdk/client-s3": "^3.0.0"}}',
        )
        zf.writestr("src/index.ts", "import express from 'express';\nconst app = express();\n")
    return buf.getvalue()


def test_upload_capabilities_serverless_and_truthful_blob_fallback(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "caps.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("BLOB_READ_WRITE_TOKEN", raising=False)
    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()
    reset_rate_limiter()

    app = create_app()
    with TestClient(app) as tc:
        caps = tc.get("/v1/uploads/capabilities").json()
        assert caps["isServerless"] is True
        assert caps["vercelPayloadCapMB"] == 4.5
        assert caps["maxDirectZipMB"] == 4.0
        assert caps["directBlobUploadEnabled"] is False

        reg = tc.post(
            "/v1/auth/register",
            json={"name": "Upload User", "email": "upfallback@example.com", "password": "StrongPassword!123"},
        )
        headers = {"Authorization": f"Bearer {reg.json()['accessToken']}"}
        proj = tc.post(
            "/v1/projects",
            json={"name": "Blob Fallback Proj", "description": "", "inputType": "zip"},
            headers=headers,
        ).json()

        init_resp = tc.post(
            f"/v1/projects/{proj['projectId']}/uploads/blob-init",
            json={"filename": "large-app.zip", "sizeBytes": 10_000_000, "contentType": "application/zip"},
            headers=headers,
        )
        assert init_resp.status_code == 501
        assert init_resp.json()["error"]["code"] == "BLOB_NOT_CONFIGURED"

    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()
    reset_rate_limiter()


def test_blob_upload_protocol_ssrf_ownership_and_cleanup(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rw_token = "vercel_blob_rw_TestStore999_SecretKeyForUnitTest"
    db_file = tmp_path / "blob_flow.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", rw_token)
    monkeypatch.setenv("BLOB_ACCESS_MODE", "private")
    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()
    reset_rate_limiter()

    zip_payload = _sample_zip_bytes()
    deleted_urls: list[str] = []
    downloaded_requests: list[tuple[str, bool, str]] = []

    class FakeStreamResp:
        def __init__(self, content: bytes) -> None:
            self._content = content
            self.status_code = 200
            self.headers = {"content-length": str(len(content))}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def raise_for_status(self) -> None:
            return None

        def iter_bytes(self, chunk_size: int = 65536):
            yield self._content

    class FakeDeleteResp:
        status_code = 200

    class FakeHttpxClient:
        def __init__(self, *args, follow_redirects: bool = True, **kwargs) -> None:
            self.follow_redirects = follow_redirects

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def stream(self, method: str, url: str, headers: dict | None = None):
            downloaded_requests.append(
                (url, self.follow_redirects, (headers or {}).get("Authorization", ""))
            )
            return FakeStreamResp(current_blob_bytes["data"])

        def post(self, url: str, json: dict | None = None, headers: dict | None = None):
            if json and "urls" in json:
                deleted_urls.extend(json["urls"])
            return FakeDeleteResp()

    current_blob_bytes = {"data": zip_payload}
    monkeypatch.setattr("app.services.blob_storage.httpx.Client", FakeHttpxClient)

    app = create_app()
    with TestClient(app) as tc:
        u1 = tc.post(
            "/v1/auth/register",
            json={"name": "Owner", "email": "owner-blob@example.com", "password": "StrongPassword!123"},
        ).json()
        u2 = tc.post(
            "/v1/auth/register",
            json={"name": "Other", "email": "other-blob@example.com", "password": "StrongPassword!123"},
        ).json()
        h1 = {"Authorization": f"Bearer {u1['accessToken']}"}
        h2 = {"Authorization": f"Bearer {u2['accessToken']}"}

        proj = tc.post(
            "/v1/projects",
            json={"name": "Blob Ingest Project", "description": "", "inputType": "zip"},
            headers=h1,
        ).json()
        pid = proj["projectId"]

        # Reject invalid extension and MIME type on blob-init
        bad_ext = tc.post(
            f"/v1/projects/{pid}/uploads/blob-init",
            json={"filename": "script.sh", "sizeBytes": 1000, "contentType": "application/zip"},
            headers=h1,
        )
        assert bad_ext.status_code == 400
        bad_mime = tc.post(
            f"/v1/projects/{pid}/uploads/blob-init",
            json={"filename": "app.zip", "sizeBytes": 1000, "contentType": "text/plain"},
            headers=h1,
        )
        assert bad_mime.status_code == 400

        # Authorized init
        init = tc.post(
            f"/v1/projects/{pid}/uploads/blob-init",
            json={"filename": "../../evil path/app.zip", "sizeBytes": len(zip_payload), "contentType": "application/zip"},
            headers=h1,
        )
        assert init.status_code == 200
        init_data = init.json()
        assert init_data["blobAccessMode"] == "private"
        assert ".." not in init_data["pathname"]
        assert init_data["pathname"].startswith(f"mcde-uploads/{u1['user']['userId']}/{pid}/")

        # Token exchange returns valid HMAC-signed @vercel/blob/client token
        tok_resp = tc.post(
            f"/v1/projects/{pid}/uploads/blob-token",
            json={
                "type": "blob.generate-client-token",
                "payload": {
                    "pathname": init_data["pathname"],
                    "clientPayload": json.dumps({"uploadId": init_data["uploadId"]}),
                    "multipart": False,
                },
            },
            headers=h1,
        )
        assert tok_resp.status_code == 200
        client_token = tok_resp.json()["clientToken"]
        assert client_token.startswith("vercel_blob_client_TestStore999_")
        wrapped = base64.b64decode(client_token.split("_", 4)[4]).decode("utf-8")
        sig_hex, encoded_payload = wrapped.split(".", 1)
        expected_sig = hmac.new(
            rw_token.encode("utf-8"), encoded_payload.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        assert hmac.compare_digest(sig_hex, expected_sig)

        # User 2 cannot steal User 1's upload session
        steal = tc.post(
            f"/v1/projects/{pid}/uploads/blob-token",
            json={
                "type": "blob.generate-client-token",
                "payload": {
                    "pathname": init_data["pathname"],
                    "clientPayload": json.dumps({"uploadId": init_data["uploadId"]}),
                },
            },
            headers=h2,
        )
        assert steal.status_code == 403

        # SSRF attempt with external host must fail cleanly with INVALID_BLOB_URL
        ssrf = tc.post(
            f"/v1/projects/{pid}/uploads/blob-ingest",
            json={
                "uploadId": init_data["uploadId"],
                "pathname": init_data["pathname"],
                "blobUrl": "https://169.254.169.254/latest/meta-data/",
            },
            headers=h1,
        )
        assert ssrf.status_code == 400
        assert ssrf.json()["error"]["code"] == "INVALID_BLOB_URL"

        # Canonical URL succeeds, sets follow_redirects=False, and deletes temporary Blob
        canonical_url = f"https://TestStore999.private.blob.vercel-storage.com/{init_data['pathname']}"
        ingest = tc.post(
            f"/v1/projects/{pid}/uploads/blob-ingest",
            json={
                "uploadId": init_data["uploadId"],
                "pathname": init_data["pathname"],
                "blobUrl": canonical_url,
            },
            headers=h1,
        )
        assert ingest.status_code == 200
        assert len(ingest.json()["analysisRun"]["findings"]) >= 2
        assert downloaded_requests == [(canonical_url, False, f"Bearer {rw_token}")]
        assert canonical_url in deleted_urls

        _eng, sf, _dialect = get_engine_and_sessionmaker()
        assert sf is not None
        with sf() as db:
            row = db.get(PendingBlobUpload, init_data["uploadId"])
            assert row is not None
            assert row.status == "consumed"
            assert row.cleaned_at is not None

        # Replay of consumed upload session rejected
        replay = tc.post(
            f"/v1/projects/{pid}/uploads/blob-ingest",
            json={
                "uploadId": init_data["uploadId"],
                "pathname": init_data["pathname"],
                "blobUrl": canonical_url,
            },
            headers=h1,
        )
        assert replay.status_code == 409
        assert replay.json()["error"]["code"] == "UPLOAD_SESSION_CLOSED"

        # Cleanup STILL executes when ingested archive contains path traversal!
        bad_zip_buf = io.BytesIO()
        with zipfile.ZipFile(bad_zip_buf, "w") as zf:
            zf.writestr("../escape.txt", "evil")
        current_blob_bytes["data"] = bad_zip_buf.getvalue()
        deleted_urls.clear()

        init2 = tc.post(
            f"/v1/projects/{pid}/uploads/blob-init",
            json={"filename": "traversal.zip", "sizeBytes": len(current_blob_bytes["data"]), "contentType": "application/zip"},
            headers=h1,
        ).json()
        canonical_url2 = f"https://TestStore999.private.blob.vercel-storage.com/{init2['pathname']}"
        bad_ingest = tc.post(
            f"/v1/projects/{pid}/uploads/blob-ingest",
            json={
                "uploadId": init2["uploadId"],
                "pathname": init2["pathname"],
                "blobUrl": canonical_url2,
            },
            headers=h1,
        )
        assert bad_ingest.status_code == 400
        assert bad_ingest.json()["error"]["code"] == "ZIP_PATH_TRAVERSAL_REJECTED"
        assert canonical_url2 in deleted_urls

    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()
    reset_rate_limiter()


def test_ssrf_url_validation_variants() -> None:
    good = validate_blob_url_for_upload(
        blob_url="https://Store123.private.blob.vercel-storage.com/mcde-uploads/u/p/id/app.zip",
        expected_pathname="mcde-uploads/u/p/id/app.zip",
        store_id="Store123",
        access_mode="private",
    )
    assert good.startswith("https://Store123.private.blob.vercel-storage.com/")

    for bad_url in (
        "http://Store123.private.blob.vercel-storage.com/mcde-uploads/u/p/id/app.zip",
        "https://Store123.public.blob.vercel-storage.com/mcde-uploads/u/p/id/app.zip",
        "https://OtherStore.private.blob.vercel-storage.com/mcde-uploads/u/p/id/app.zip",
        "https://Store123.private.blob.vercel-storage.com:8443/mcde-uploads/u/p/id/app.zip",
        "https://Store123.private.blob.vercel-storage.com/mcde-uploads/u/p/id/app.zip?token=evil",
        "https://evil.com/mcde-uploads/u/p/id/app.zip",
    ):
        with pytest.raises(AppError) as exc:
            validate_blob_url_for_upload(
                blob_url=bad_url,
                expected_pathname="mcde-uploads/u/p/id/app.zip",
                store_id="Store123",
                access_mode="private",
            )
        assert exc.value.code == "INVALID_BLOB_URL"


def test_zip_bomb_encrypted_corrupt_and_github_branch_validation() -> None:
    # Corrupt archive rejected cleanly
    with pytest.raises(AppError) as exc_bad:
        inspect_zip_bytes(b"not-a-valid-zip", Settings())
    assert exc_bad.value.code == "INVALID_ARCHIVE"

    # Encrypted flag rejection via modified ZipInfo flag_bits
    enc_buf = io.BytesIO()
    with zipfile.ZipFile(enc_buf, "w") as zf:
        zf.writestr("package.json", '{"dependencies": {}}')
    raw_enc = bytearray(enc_buf.getvalue())
    # Set bit 0 (general purpose encrypted bit) in local file header and central directory
    raw_enc[6] |= 0x01
    cd_idx = raw_enc.rfind(b"PK\x01\x02")
    assert cd_idx != -1
    raw_enc[cd_idx + 8] |= 0x01
    with pytest.raises(AppError) as exc_enc:
        inspect_zip_bytes(bytes(raw_enc), Settings())
    assert exc_enc.value.code == "ENCRYPTED_ARCHIVE_REJECTED"

    # Declared expanded size ZIP bomb check (exceeds 5x ceiling before decompression)
    bomb_buf = io.BytesIO()
    with zipfile.ZipFile(bomb_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("package.json", "A" * 6_000_000)
    with pytest.raises(AppError) as exc_bomb:
        inspect_zip_bytes(bomb_buf.getvalue(), Settings(max_zip_expanded_mb=1))
    assert exc_bomb.value.code == "ARCHIVE_EXPANDED_TOO_LARGE"

    # GitHub unsafe branch / non-github URL validation
    with pytest.raises(AppError) as exc_branch:
        fetch_github_readonly("https://github.com/octocat/hello-world", "main;rm -rf /", None, Settings())
    assert exc_branch.value.code == "INVALID_GITHUB_BRANCH"

    with pytest.raises(AppError) as exc_host:
        fetch_github_readonly("https://internal.corp/repo", "main", None, Settings())
    assert exc_host.value.code == "INVALID_GITHUB_URL"
    assert httpx is not None
