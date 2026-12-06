"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed environment settings for local dev and Vercel serverless deployment."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Multi-Cloud Decision Engine API"
    project_title: str = (
        "Multi-Cloud Decision Engine: An Explainable Cloud Architecture "
        "Recommendation and Optimization Platform"
    )
    api_version: str = "0.1.0"
    app_env: str = "development"
    vercel: Optional[str] = None
    vercel_env: Optional[str] = None

    # Database: PostgreSQL required for deployed environments; SQLite fallback for local dev only.
    database_url: Optional[str] = None
    database_postgres_url: Optional[str] = None
    postgres_url: Optional[str] = None
    database_postgres_prisma_url: Optional[str] = None
    postgres_prisma_url: Optional[str] = None
    database_postgres_url_non_pooling: Optional[str] = None
    postgres_url_non_pooling: Optional[str] = None
    allow_ephemeral_sqlite_on_vercel: bool = False

    # Comma-separated CORS allowlist
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Optional integrations (must remain optional so bundled demo works with zero secrets)
    github_readonly_token: Optional[str] = None
    blob_read_write_token: Optional[str] = None

    # Import & security safeguards (synopsis targets + serverless direct-body bounds)
    max_zip_mb_local: int = 50
    max_zip_mb_serverless: float = 4.5
    max_zip_expanded_mb: int = 200
    max_zip_files: int = 5000
    max_inspected_file_bytes: int = 1_048_576
    default_retention_hours: int = 24

    @property
    def is_serverless(self) -> bool:
        return bool(self.vercel or self.vercel_env)

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        return origins or ["http://localhost:5173"]

    @property
    def database_url_source(self) -> str:
        """Return the env var name or local mode providing the database URL (never credentials)."""
        candidates = (
            ("DATABASE_URL", self.database_url),
            ("DATABASE_POSTGRES_URL", self.database_postgres_url),
            ("POSTGRES_URL", self.postgres_url),
            ("DATABASE_POSTGRES_PRISMA_URL", self.database_postgres_prisma_url),
            ("POSTGRES_PRISMA_URL", self.postgres_prisma_url),
            ("DATABASE_POSTGRES_URL_NON_POOLING", self.database_postgres_url_non_pooling),
            ("POSTGRES_URL_NON_POOLING", self.postgres_url_non_pooling),
        )
        for name, value in candidates:
            if value and value.strip():
                return name
        if self.is_serverless and not self.allow_ephemeral_sqlite_on_vercel:
            return "unconfigured"
        if self.is_serverless and self.allow_ephemeral_sqlite_on_vercel:
            return "sqlite_ephemeral"
        return "sqlite_local"

    @property
    def effective_database_url(self) -> Optional[str]:
        for candidate in (
            self.database_url,
            self.database_postgres_url,
            self.postgres_url,
            self.database_postgres_prisma_url,
            self.postgres_prisma_url,
            self.database_postgres_url_non_pooling,
            self.postgres_url_non_pooling,
        ):
            if candidate and candidate.strip():
                return candidate.strip()
        if self.is_serverless and not self.allow_ephemeral_sqlite_on_vercel:
            return None
        if self.is_serverless and self.allow_ephemeral_sqlite_on_vercel:
            return "sqlite:////tmp/multicloud_ephemeral_demo.db"
        data_dir = Path(__file__).resolve().parents[2] / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{data_dir / 'demo.db'}"

    @property
    def effective_max_direct_zip_bytes(self) -> int:
        if self.is_serverless:
            # Vercel Function request bodies cap at 4.5 MB
            return int(self.max_zip_mb_serverless * 1024 * 1024)
        return int(self.max_zip_mb_local * 1024 * 1024)

    @property
    def effective_max_direct_zip_mb(self) -> float:
        return self.max_zip_mb_serverless if self.is_serverless else float(self.max_zip_mb_local)

    @property
    def blob_upload_configured(self) -> bool:
        return bool(self.blob_read_write_token and self.blob_read_write_token.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
