"""Pytest fixtures providing isolated temporary SQLite databases per test."""

from collections.abc import Generator
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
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
    ):
        monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()

    app = create_app()
    with TestClient(app) as tc:
        yield tc

    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()
