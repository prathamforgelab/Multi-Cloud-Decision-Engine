"""Tests for database persistence across restarts, rollback recovery, concurrency, and PostgreSQL integration."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import os
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.rate_limit import reset_rate_limiter
from app.db.base import get_engine_and_sessionmaker, reset_engine_cache
from app.db.migrations import ensure_initialized, reset_initialization_cache
from app.db.models import User
from app.main import create_app


def test_persistence_across_backend_restarts_and_rollback_recovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "persist_restart.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    for key in ("VERCEL", "VERCEL_ENV"):
        monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()
    reset_rate_limiter()

    app1 = create_app()
    with TestClient(app1) as c1:
        reg = c1.post(
            "/v1/auth/register",
            json={
                "name": "Restart Persist User",
                "email": "persist@example.com",
                "password": "StrongPassword!123",
            },
        )
        assert reg.status_code == 201
        token = reg.json()["accessToken"]
        hdrs = {"Authorization": f"Bearer {token}"}

        proj = c1.post(
            "/v1/projects",
            json={"name": "Persistent Project", "description": "Survives restart", "inputType": "sample"},
            headers=hdrs,
        ).json()
        pid = proj["projectId"]
        prof = proj["profiles"][0]
        assert (
            c1.put(
                f"/v1/projects/{pid}/requirement-profiles",
                json={
                    "workload": prof["workload"],
                    "weights": prof["weights"],
                    "sourcesMap": prof["sourcesMap"],
                    "notes": "Persist confirmation",
                    "confirm": True,
                },
                headers=hdrs,
            ).status_code
            == 200
        )

    # Simulate transaction rollback / IntegrityError recovery on same database
    _eng, sf, _dialect = get_engine_and_sessionmaker()
    assert sf is not None
    with sf() as db:
        dup_user = User(
            user_id="usr_dup_attempt",
            email="persist@example.com",  # violates UNIQUE constraint
            name="Dup",
            created_at=datetime.now(timezone.utc),
        )
        db.add(dup_user)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        # Session remains clean after rollback
        assert db.query(User).filter(User.email == "persist@example.com").count() == 1

    # Simulate cold backend restart by clearing all module-level caches & re-creating app
    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()
    reset_rate_limiter()

    app2 = create_app()
    with TestClient(app2) as c2:
        me = c2.get("/v1/auth/me", headers=hdrs)
        assert me.status_code == 200
        assert me.json()["email"] == "persist@example.com"

        loaded = c2.get(f"/v1/projects/{pid}", headers=hdrs)
        assert loaded.status_code == 200
        assert loaded.json()["latestProfileConfirmed"] is True

    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()
    reset_rate_limiter()


def test_shared_db_rate_limiter_across_multiple_app_instances(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify rate limiting persists across independent app/memory instances via the DB counter table."""
    db_file = tmp_path / "shared_rl.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("AUTH_RATE_LIMIT_PER_MINUTE", "3")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()
    reset_rate_limiter()

    app_instance_a = create_app()
    with TestClient(app_instance_a) as ca:
        for i in range(2):
            r = ca.post(
                "/v1/auth/login",
                json={"email": f"u{i}@example.com", "password": "BadPassword!123"},
                headers={"x-forwarded-for": "203.0.113.42"},
            )
            assert r.status_code == 401

    # Simulate cold second serverless instance: wipe in-memory limiter and engine cache
    reset_rate_limiter()
    reset_engine_cache()
    app_instance_b = create_app()
    with TestClient(app_instance_b) as cb:
        # 3rd request allowed, 4th blocked with 429 across instances
        r3 = cb.post(
            "/v1/auth/login",
            json={"email": "u3@example.com", "password": "BadPassword!123"},
            headers={"x-forwarded-for": "203.0.113.42"},
        )
        assert r3.status_code == 401
        r4 = cb.post(
            "/v1/auth/login",
            json={"email": "u4@example.com", "password": "BadPassword!123"},
            headers={"x-forwarded-for": "203.0.113.42"},
        )
        assert r4.status_code == 429
        assert r4.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
        assert int(r4.headers["Retry-After"]) >= 1

    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()
    reset_rate_limiter()


def test_concurrent_requests_against_shared_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "concurrent.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("WRITE_RATE_LIMIT_PER_MINUTE", "200")
    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()
    reset_rate_limiter()

    app = create_app()
    with TestClient(app) as tc:
        reg = tc.post(
            "/v1/auth/register",
            json={
                "name": "Concurrent User",
                "email": "concurrent@example.com",
                "password": "StrongPassword!123",
            },
        ).json()
        hdrs = {"Authorization": f"Bearer {reg['accessToken']}"}

        def _create_one(idx: int) -> int:
            resp = tc.post(
                "/v1/projects",
                json={"name": f"Conc App {idx}", "description": "Concurrency check", "inputType": "manual"},
                headers=hdrs,
            )
            return resp.status_code

        with ThreadPoolExecutor(max_workers=4) as pool:
            statuses = list(pool.map(_create_one, range(6)))

        assert all(s == 201 for s in statuses)
        projects = tc.get("/v1/projects", headers=hdrs).json()
        assert len(projects) == 6

    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()
    reset_rate_limiter()


@pytest.mark.skipif(
    not os.environ.get("TEST_POSTGRES_URL"),
    reason="External PostgreSQL database (TEST_POSTGRES_URL) not configured in this environment",
)
def test_live_postgresql_pg8000_lifecycle_and_migrations(monkeypatch: pytest.MonkeyPatch) -> None:
    """Full PostgreSQL integration test executed in CI (postgres service) or against live test DB."""
    pg_url = os.environ["TEST_POSTGRES_URL"]
    raw_eng = create_engine(pg_url.replace("postgresql://", "postgresql+pg8000://", 1), future=True)

    # Clean public tables first for deterministic isolated CI run and test pre-Phase-1 additive migration
    with raw_eng.begin() as conn:
        conn.execute(
            text(
                """
                DO $$
                DECLARE r RECORD;
                BEGIN
                  FOR r IN (SELECT tablename FROM pg_tables WHERE schemaname = 'public') LOOP
                    EXECUTE 'DROP TABLE IF EXISTS ' || quote_ident(r.tablename) || ' CASCADE';
                  END LOOP;
                END $$;
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE users (
                  user_id VARCHAR(64) PRIMARY KEY,
                  email VARCHAR(255) NOT NULL UNIQUE,
                  name VARCHAR(255) NOT NULL,
                  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
        )
        conn.execute(
            text(
                "INSERT INTO users (user_id, email, name) VALUES ('usr_pg_legacy', 'pglegacy@example.com', 'PG Legacy')"
            )
        )

    sf_check = sessionmaker(bind=raw_eng, autoflush=False, autocommit=False, expire_on_commit=False)
    ensure_initialized(raw_eng, sf_check)
    insp = inspect(raw_eng)
    user_cols = {c["name"] for c in insp.get_columns("users")}
    assert {"password_hash", "is_demo", "is_active", "updated_at"}.issubset(user_cols)
    assert "rate_limit_counters" in insp.get_table_names()
    raw_eng.dispose()

    # Now boot full FastAPI app via DATABASE_URL & VERCEL=1 (NullPool + PostgreSQL mode)
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("DATABASE_URL", pg_url)
    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()
    reset_rate_limiter()

    app = create_app()
    with TestClient(app) as tc:
        health = tc.get("/health").json()
        assert health["database"]["dialect"] == "postgresql"
        assert health["database"]["durable"] is True
        assert health["database"]["connected"] is True

        reg = tc.post(
            "/v1/auth/register",
            json={"name": "PG User", "email": "pguser@example.com", "password": "StrongPassword!123"},
        )
        assert reg.status_code == 201
        hdrs = {"Authorization": f"Bearer {reg.json()['accessToken']}"}

        demo = tc.post("/v1/demo/load", headers=hdrs).json()
        pid = demo["projectId"]
        prof = demo["profiles"][0]
        assert (
            tc.put(
                f"/v1/projects/{pid}/requirement-profiles",
                json={
                    "workload": prof["workload"],
                    "weights": prof["weights"],
                    "sourcesMap": prof["sourcesMap"],
                    "confirm": True,
                },
                headers=hdrs,
            ).status_code
            == 200
        )
        rec = tc.post(f"/v1/projects/{pid}/recommendations", json={}, headers=hdrs)
        assert rec.status_code == 200 and rec.json()["feasibleCount"] == 4
        assert tc.delete(f"/v1/projects/{pid}", headers=hdrs).status_code == 204
        assert tc.post("/v1/auth/logout", headers=hdrs).status_code == 204

    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()
    reset_rate_limiter()


def test_init_db_tolerates_concurrent_ddl_race_when_tables_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulate concurrent cold-start PostgreSQL create_all IntegrityError when schema already landed."""
    from app.db.base import Base
    from app.db.migrations import init_db

    eng = create_engine(f"sqlite:///{tmp_path / 'race_ddl.db'}", future=True)
    Base.metadata.create_all(bind=eng)
    sf = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)

    def _raise_race(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise IntegrityError("CREATE TABLE auth_sessions ...", {}, Exception("duplicate type auth_sessions"))

    monkeypatch.setattr(Base.metadata, "create_all", _raise_race)
    init_db(eng, sf)
    assert "auth_sessions" in inspect(eng).get_table_names()
    eng.dispose()
