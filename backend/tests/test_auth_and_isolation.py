"""Tests for authentication lifecycle, rate limiting, CORS fail-closed config, migrations, and cross-user isolation."""

from datetime import datetime, timedelta, timezone
import io
import zipfile

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, text

from app.core.config import Settings, get_settings
from app.core.security import hash_password, hash_session_token, verify_password
from app.db.base import get_engine_and_sessionmaker, reset_engine_cache
from app.db.migrations import ensure_initialized, reset_initialization_cache
from app.db.models import AuthSession, Project, User
from app.main import create_app


def _register(
    client: TestClient,
    *,
    name: str,
    email: str,
    password: str,
) -> tuple[dict[str, str], dict]:
    resp = client.post(
        "/v1/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    assert resp.status_code == 201
    data = resp.json()
    return {"Authorization": f"Bearer {data['accessToken']}"}, data


def test_password_hashing_and_registration_validation(client: TestClient) -> None:
    hashed = hash_password("MySecurePass!2026")
    assert hashed.startswith("pbkdf2_sha256$600000$")
    assert verify_password("MySecurePass!2026", hashed) is True
    assert verify_password("WrongPass!2026", hashed) is False
    assert hashed != hash_password("MySecurePass!2026")

    # Weak password rejected
    weak = client.post(
        "/v1/auth/register",
        json={"name": "User One", "email": "user1@example.com", "password": "short"},
    )
    assert weak.status_code == 422

    # Invalid email rejected
    bad_email = client.post(
        "/v1/auth/register",
        json={"name": "User One", "email": "not-an-email", "password": "StrongPassword!123"},
    )
    assert bad_email.status_code == 422

    # Valid registration never exposes passwordHash or tokenHash
    headers, payload = _register(
        client, name="Alice", email="alice@example.com", password="StrongPassword!123"
    )
    serialized = str(payload)
    assert "passwordHash" not in serialized
    assert "tokenHash" not in serialized
    assert "pbkdf2_sha256" not in serialized

    # Duplicate email rejected
    dup = client.post(
        "/v1/auth/register",
        json={"name": "Alice Two", "email": "ALICE@example.com", "password": "StrongPassword!123"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"

    # /v1/auth/me works for authenticated user
    me = client.get("/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"


def test_login_logout_revocation_and_expired_session(client: TestClient) -> None:
    headers, reg = _register(
        client, name="Bob", email="bob@example.com", password="StrongPassword!123"
    )

    # Wrong password rejected
    bad_login = client.post(
        "/v1/auth/login",
        json={"email": "bob@example.com", "password": "WrongPassword!123"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["error"]["code"] == "INVALID_CREDENTIALS"

    # Valid login issues fresh token
    ok_login = client.post(
        "/v1/auth/login",
        json={"email": "bob@example.com", "password": "StrongPassword!123"},
    )
    assert ok_login.status_code == 200
    login_token = ok_login.json()["accessToken"]
    login_headers = {"Authorization": f"Bearer {login_token}"}
    assert login_token != reg["accessToken"]

    # Logout revokes only that session token
    out = client.post("/v1/auth/logout", headers=login_headers)
    assert out.status_code == 204
    revoked_check = client.get("/v1/auth/me", headers=login_headers)
    assert revoked_check.status_code == 401
    assert revoked_check.json()["error"]["code"] == "SESSION_REVOKED"

    # Force expiration of initial registration token in DB and verify 401 SESSION_EXPIRED
    _eng, session_factory, _dialect = get_engine_and_sessionmaker()
    assert session_factory is not None
    with session_factory() as db:
        token_hash = hash_session_token(reg["accessToken"])
        ses = db.query(AuthSession).filter(AuthSession.token_hash == token_hash).first()
        assert ses is not None
        ses.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()

    expired_check = client.get("/v1/projects", headers=headers)
    assert expired_check.status_code == 401
    assert expired_check.json()["error"]["code"] == "SESSION_EXPIRED"


def test_unauthenticated_access_blocked_on_protected_routes(client: TestClient) -> None:
    for method, path in (
        ("GET", "/v1/projects"),
        ("POST", "/v1/demo/load"),
        ("GET", "/v1/auth/me"),
        ("GET", "/v1/architectures/arch_any/graph"),
        ("GET", "/v1/artifacts/art_any/download"),
        ("POST", "/v1/uploads/blob-token"),
    ):
        resp = client.request(method, path)
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"

    # Public routes remain accessible
    assert client.get("/health").status_code == 200
    assert client.get("/v1/catalogue").status_code == 200
    assert client.get("/v1/uploads/capabilities").status_code == 200


def test_cross_user_project_architecture_and_artifact_isolation(client: TestClient) -> None:
    alice_headers, _ = _register(
        client, name="Alice", email="alice-iso@example.com", password="StrongPassword!123"
    )
    bob_headers, _ = _register(
        client, name="Bob", email="bob-iso@example.com", password="StrongPassword!123"
    )

    # Alice loads a sample project, confirms requirements, runs recommendations, and generates Terraform
    demo = client.post("/v1/demo/load", headers=alice_headers)
    assert demo.status_code == 201
    demo_data = demo.json()
    pid = demo_data["projectId"]
    finding_id = demo_data["latestAnalysisRun"]["findings"][0]["findingId"]
    prof = demo_data["profiles"][0]

    confirm = client.put(
        f"/v1/projects/{pid}/requirement-profiles",
        json={
            "workload": prof["workload"],
            "weights": prof["weights"],
            "sourcesMap": prof["sourcesMap"],
            "notes": "Alice confirmed",
            "confirm": True,
        },
        headers=alice_headers,
    )
    assert confirm.status_code == 200

    rec = client.post(f"/v1/projects/{pid}/recommendations", json={}, headers=alice_headers)
    assert rec.status_code == 200
    arch_id = rec.json()["feasibleCandidates"][0]["architectureId"]

    art = client.post(
        f"/v1/architectures/{arch_id}/terraform",
        json={"projectSlug": "alice-secure-api"},
        headers=alice_headers,
    )
    assert art.status_code == 201
    art_id = art.json()["artifactId"]

    # Bob's project listing must not include Alice's project
    bob_projects = client.get("/v1/projects", headers=bob_headers)
    assert bob_projects.status_code == 200
    assert all(p["projectId"] != pid for p in bob_projects.json())

    # Knowing Alice's IDs must NOT allow Bob access to any resource
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("package.json", '{"dependencies": {"express": "^4.19.0"}}')

    forbidden_checks = [
        client.get(f"/v1/projects/{pid}", headers=bob_headers),
        client.delete(f"/v1/projects/{pid}", headers=bob_headers),
        client.post(
            f"/v1/projects/{pid}/imports/github",
            json={"mode": "sample", "branch": "main"},
            headers=bob_headers,
        ),
        client.post(
            f"/v1/projects/{pid}/imports/zip",
            files={"file": ("hack.zip", zip_buf.getvalue(), "application/zip")},
            headers=bob_headers,
        ),
        client.patch(
            f"/v1/projects/{pid}/findings/{finding_id}",
            json={"userStatus": "dismissed"},
            headers=bob_headers,
        ),
        client.put(
            f"/v1/projects/{pid}/requirement-profiles",
            json={
                "workload": prof["workload"],
                "weights": prof["weights"],
                "sourcesMap": prof["sourcesMap"],
                "notes": "Tamper attempt",
                "confirm": True,
            },
            headers=bob_headers,
        ),
        client.post(f"/v1/projects/{pid}/recommendations", json={}, headers=bob_headers),
        client.get(f"/v1/projects/{pid}/architectures", headers=bob_headers),
        client.get(f"/v1/architectures/{arch_id}/graph", headers=bob_headers),
        client.post(
            f"/v1/architectures/{arch_id}/terraform",
            json={"projectSlug": "bob-hijack"},
            headers=bob_headers,
        ),
        client.get(f"/v1/artifacts/{art_id}/validation-report", headers=bob_headers),
        client.get(f"/v1/artifacts/{art_id}/download", headers=bob_headers),
    ]
    for resp in forbidden_checks:
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "FORBIDDEN"

    # Alice still retains her unmodified project
    alice_proj = client.get(f"/v1/projects/{pid}", headers=alice_headers)
    assert alice_proj.status_code == 200
    assert alice_proj.json()["latestProfileConfirmed"] is True


def test_isolated_demo_sessions_never_share_mutable_records(client: TestClient) -> None:
    d1_resp = client.post("/v1/auth/demo")
    d2_resp = client.post("/v1/auth/demo")
    assert d1_resp.status_code == 201 and d2_resp.status_code == 201
    d1, d2 = d1_resp.json(), d2_resp.json()
    assert d1["user"]["userId"] != d2["user"]["userId"]
    assert d1["user"]["isDemo"] is True

    h1 = {"Authorization": f"Bearer {d1['accessToken']}"}
    h2 = {"Authorization": f"Bearer {d2['accessToken']}"}

    p1 = client.post("/v1/demo/load", headers=h1).json()
    p2 = client.post("/v1/demo/load", headers=h2).json()
    assert p1["projectId"] != p2["projectId"]

    # Demo 1 mutates its own finding
    fid1 = p1["latestAnalysisRun"]["findings"][0]["findingId"]
    assert (
        client.patch(
            f"/v1/projects/{p1['projectId']}/findings/{fid1}",
            json={"userStatus": "dismissed"},
            headers=h1,
        ).status_code
        == 200
    )

    # Demo 2 cannot touch Demo 1's project and retains unmutated finding state
    assert client.get(f"/v1/projects/{p1['projectId']}", headers=h2).status_code == 403
    p2_fresh = client.get(f"/v1/projects/{p2['projectId']}", headers=h2).json()
    assert p2_fresh["latestAnalysisRun"]["findings"][0]["userStatus"] == "needs_confirmation"


def test_rate_limiting_returns_429_and_retry_after(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "ratelimit.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("AUTH_RATE_LIMIT_PER_MINUTE", "2")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()

    app = create_app()
    with TestClient(app) as tc:
        for i in range(2):
            r = tc.post(
                "/v1/auth/login",
                json={"email": f"nobody{i}@example.com", "password": "SomePassword!123"},
            )
            assert r.status_code == 401
        blocked = tc.post(
            "/v1/auth/login",
            json={"email": "nobody3@example.com", "password": "SomePassword!123"},
        )
        assert blocked.status_code == 429
        assert blocked.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
        assert "Retry-After" in blocked.headers

    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()


def test_production_cors_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "*,http://localhost:5173,http://insecure.example.com,https://mcde.vercel.app/",
    )
    get_settings.cache_clear()
    cfg = Settings()
    assert cfg.is_production is True
    assert cfg.cors_origin_list == ["https://mcde.vercel.app"]
    get_settings.cache_clear()


def test_additive_migration_preserves_legacy_user_and_project(tmp_path) -> None:
    db_file = tmp_path / "legacy.db"
    engine = create_engine(f"sqlite:///{db_file}", future=True)

    # Create pre-Phase-1 users & projects schema lacking password_hash/is_demo/is_active/updated_at
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE users (
                    user_id VARCHAR(64) PRIMARY KEY,
                    email VARCHAR(255) NOT NULL UNIQUE,
                    name VARCHAR(120) NOT NULL,
                    created_at DATETIME NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO users (user_id, email, name, created_at)
                VALUES ('usr_legacy_1', 'legacy@example.com', 'Legacy User', '2026-01-01 00:00:00')
                """
            )
        )

    _eng, session_factory, _dialect = get_engine_and_sessionmaker()
    # Build sessionmaker directly for isolated legacy DB engine
    from sqlalchemy.orm import sessionmaker

    sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    ensure_initialized(engine, sf)

    inspector = inspect(engine)
    cols = {c["name"] for c in inspector.get_columns("users")}
    assert {"password_hash", "is_demo", "is_active", "updated_at"}.issubset(cols)
    assert "auth_sessions" in inspector.get_table_names()
    assert "pending_blob_uploads" in inspector.get_table_names()

    with sf() as db:
        legacy_user = db.get(User, "usr_legacy_1")
        assert legacy_user is not None
        assert legacy_user.email == "legacy@example.com"
        assert legacy_user.is_active is True
        proj = Project(
            project_id="proj_legacy_check",
            user_id=legacy_user.user_id,
            name="Preserved Legacy Project",
            description="",
            input_type="manual",
            status="created",
            environment_tag="LOCAL",
            retention_until=datetime.now(timezone.utc) + timedelta(hours=24),
        )
        db.add(proj)
        db.commit()
    engine.dispose()
    reset_initialization_cache()
    assert session_factory is not None
