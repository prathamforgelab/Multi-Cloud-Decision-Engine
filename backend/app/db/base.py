"""Database engine and session management supporting PostgreSQL and local SQLite."""

import ssl
from collections.abc import Generator
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import Settings, get_settings
from app.core.errors import AppError


class Base(DeclarativeBase):
    """SQLAlchemy declarative base for all application tables."""


PG8000_SAFE_QUERY_PARAMS = {"application_name", "replication"}


def _normalize_db_url_and_args(raw_url: str) -> tuple[str, dict[str, Any], str]:
    """Normalize PostgreSQL and SQLite URLs for SQLAlchemy + pg8000 / sqlite3."""
    if raw_url.startswith("sqlite"):
        return raw_url, {"check_same_thread": False, "timeout": 10}, "sqlite"

    parsed = urlparse(raw_url)
    scheme = parsed.scheme.lower()
    if scheme in {"postgres", "postgresql", "postgresql+psycopg2", "postgresql+psycopg"}:
        scheme = "postgresql+pg8000"
    elif scheme == "postgresql+pg8000":
        pass
    else:
        return raw_url, {}, scheme.split("+")[0]

    query_params = parse_qs(parsed.query, keep_blank_values=True)
    sslmode_vals = [v.lower() for v in query_params.get("sslmode", []) if v]
    ssl_vals = [v.lower() for v in query_params.get("ssl", []) if v]

    # Retain only query parameters accepted by pg8000.dbapi.connect(); pooler/libpq
    # parameters (e.g., sslmode, channel_binding, supa, pgbouncer) raise TypeError otherwise.
    filtered_query = {
        key: vals for key, vals in query_params.items() if key in PG8000_SAFE_QUERY_PARAMS
    }

    connect_args: dict[str, Any] = {}
    hostname = (parsed.hostname or "").lower()
    requires_managed_tls = hostname.endswith((".supabase.com", ".supabase.co", ".neon.tech"))
    sslmode = sslmode_vals[0] if sslmode_vals else ""

    if sslmode in {"verify-ca", "verify-full"}:
        connect_args["ssl_context"] = ssl.create_default_context()
    elif (
        sslmode in {"require", "no-verify"}
        or (sslmode != "disable" and ssl_vals and ssl_vals[0] in {"true", "1", "require"})
        or (not sslmode and requires_managed_tls)
    ):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        connect_args["ssl_context"] = ctx

    new_query = urlencode(filtered_query, doseq=True)
    normalized = urlunparse(parsed._replace(scheme=scheme, query=new_query))
    return normalized, connect_args, "postgresql"


def build_engine(settings: Settings | None = None) -> tuple[Engine | None, str]:
    """Create SQLAlchemy engine with serverless-safe pooling settings."""
    cfg = settings or get_settings()
    raw_url = cfg.effective_database_url
    if not raw_url:
        return None, "unconfigured"

    normalized_url, connect_args, dialect = _normalize_db_url_and_args(raw_url)
    engine_kwargs: dict[str, Any] = {"connect_args": connect_args, "future": True}

    if dialect == "postgresql" and cfg.is_serverless:
        # Short-lived serverless functions should not keep idle pool sockets open.
        engine_kwargs["poolclass"] = NullPool
    elif dialect == "postgresql":
        engine_kwargs["pool_pre_ping"] = True

    engine = create_engine(normalized_url, **engine_kwargs)

    if dialect == "sqlite":
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine, dialect


_engine_cache: dict[str, tuple[Engine | None, sessionmaker[Session] | None, str]] = {}


def get_engine_and_sessionmaker(
    settings: Settings | None = None,
) -> tuple[Engine | None, sessionmaker[Session] | None, str]:
    cfg = settings or get_settings()
    cache_key = f"{cfg.effective_database_url or 'none'}::{cfg.is_serverless}"
    if cache_key not in _engine_cache:
        engine, dialect = build_engine(cfg)
        factory = (
            sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
            if engine is not None
            else None
        )
        _engine_cache[cache_key] = (engine, factory, dialect)
    return _engine_cache[cache_key]


def reset_engine_cache() -> None:
    """Reset cached engine instances (useful for tests switching DB URLs)."""
    for engine, _factory, _dialect in _engine_cache.values():
        if engine is not None:
            engine.dispose()
    _engine_cache.clear()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    engine, factory, _dialect = get_engine_and_sessionmaker()
    if factory is None or engine is None:
        raise AppError(
            code="DATABASE_NOT_CONFIGURED",
            message=(
                "PostgreSQL DATABASE_URL is not configured for this deployed environment. "
                "Configure a pooled PostgreSQL connection string (e.g., Neon or Supabase) "
                "in Vercel Environment Variables."
            ),
            status_code=503,
        )

    from app.db.migrations import ensure_initialized

    ensure_initialized(engine, factory)
    db = factory()
    try:
        yield db
    finally:
        db.close()


def check_database_health(settings: Settings | None = None) -> dict[str, Any]:
    """Check database connectivity without throwing during /health inspection."""
    cfg = settings or get_settings()
    engine, _factory, dialect = get_engine_and_sessionmaker(cfg)
    if engine is None:
        return {
            "configured": False,
            "connected": False,
            "dialect": dialect,
            "durable": False,
            "note": "Set DATABASE_URL to an external PostgreSQL database for deployed persistence.",
        }
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {
            "configured": True,
            "connected": True,
            "dialect": dialect,
            "durable": dialect == "postgresql",
            "note": (
                "PostgreSQL connected."
                if dialect == "postgresql"
                else "Local SQLite active (local development only)."
            ),
        }
    except Exception:
        return {
            "configured": True,
            "connected": False,
            "dialect": dialect,
            "durable": False,
            "note": "Database connection failed. Verify DATABASE_URL credentials and TLS settings.",
        }
