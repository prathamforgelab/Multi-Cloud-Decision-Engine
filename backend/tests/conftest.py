"""Pytest fixtures providing isolated temporary SQLite databases and authenticated sessions per test."""

from collections.abc import Generator
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.rate_limit import reset_rate_limiter
from app.db.base import reset_engine_cache
from app.db.migrations import reset_initialization_cache
from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    db_file = tmp_path / "test_multicloud.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    for key in (
        "DATABASE_POSTGRES_URL",
        "POSTGRES_URL",
        "DATABASE_POSTGRES_PRISMA_URL",
        "POSTGRES_PRISMA_URL",
        "DATABASE_POSTGRES_URL_NON_POOLING",
        "POSTGRES_URL_NON_POOLING",
        "VERCEL",
        "VERCEL_ENV",
        "BLOB_READ_WRITE_TOKEN",
    ):
        monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()
    reset_rate_limiter()

    app = create_app()
    with TestClient(app) as tc:
        yield tc

    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()
    reset_rate_limiter()


@pytest.fixture()
def auth_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/v1/auth/register",
        json={
            "name": "Primary Architect",
            "email": "architect1@example.com",
            "password": "StrongPassword!123",
        },
    )
    assert resp.status_code == 201
    token = resp.json()["accessToken"]
    return {"Authorization": f"Bearer {token}"}
