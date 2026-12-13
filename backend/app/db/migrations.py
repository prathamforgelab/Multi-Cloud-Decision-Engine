"""Idempotent database schema initialization, safe additive migrations, and retention cleanup."""

from datetime import datetime, timedelta, timezone
import logging
import time

from sqlalchemy import inspect, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.security import sanitize_log_text
from app.db.base import Base

# Import models so SQLAlchemy registers every table on Base.metadata before create_all.
from app.db import models as _models  # noqa: F401

logger = logging.getLogger(__name__)

_initialized_engines: set[str] = set()


def _apply_additive_migrations(engine: Engine) -> None:
    """Safely add missing Phase 1 auth/upload columns to pre-existing databases without resetting data."""
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    if "users" not in table_names:
        return

    existing_user_cols = {col["name"] for col in inspector.get_columns("users")}
    dialect = engine.dialect.name
    bool_false = "FALSE" if dialect == "postgresql" else "0"
    bool_true = "TRUE" if dialect == "postgresql" else "1"
    ts_type = "TIMESTAMPTZ" if dialect == "postgresql" else "DATETIME"

    statements: list[str] = []
    if "password_hash" not in existing_user_cols:
        statements.append("ALTER TABLE users ADD COLUMN password_hash VARCHAR(512)")
    if "is_demo" not in existing_user_cols:
        statements.append(f"ALTER TABLE users ADD COLUMN is_demo BOOLEAN NOT NULL DEFAULT {bool_false}")
    if "is_active" not in existing_user_cols:
        statements.append(f"ALTER TABLE users ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT {bool_true}")
    if "updated_at" not in existing_user_cols:
        statements.append(f"ALTER TABLE users ADD COLUMN updated_at {ts_type}")

    if not statements:
        return

    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))
        if "updated_at" not in existing_user_cols:
            conn.execute(text("UPDATE users SET updated_at = created_at WHERE updated_at IS NULL"))
        if "projects" in table_names:
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_projects_user_id ON projects (user_id)"))


def cleanup_expired_records(
    db: Session,
    settings: Settings | None = None,
    *,
    delete_remote_blob_fn=None,
) -> dict[str, int]:
    """Safely remove expired sessions, temporary blob uploads, rate-limit windows, and expired demo data."""
    cfg = settings or get_settings()
    now = datetime.now(timezone.utc)
    from app.db.models import AuthSession, PendingBlobUpload, RateLimitCounter, User

    sessions_removed = 0
    uploads_cleaned = 0
    demo_users_removed = 0

    # 1. Remove sessions expired more than 1 hour ago or revoked > 24 hours ago
    expired_sessions = list(
        db.scalars(
            select(AuthSession).where(AuthSession.expires_at < now - timedelta(hours=1))
        ).all()
    )
    for ses in expired_sessions:
        db.delete(ses)
        sessions_removed += 1

    # 2. Clean expired pending blob uploads and invoke best-effort remote blob cleanup
    expired_uploads = list(
        db.scalars(
            select(PendingBlobUpload).where(
                PendingBlobUpload.expires_at < now,
                PendingBlobUpload.status == "pending",
            )
        ).all()
    )
    for up in expired_uploads:
        if delete_remote_blob_fn and up.blob_url:
            try:
                delete_remote_blob_fn(up.blob_url, cfg)
            except Exception as exc:
                logger.warning("Expired blob cleanup failed (%s)", sanitize_log_text(str(exc)))
        up.status = "expired"
        up.cleaned_at = now
        uploads_cleaned += 1

    # 3. Clean expired isolated demo users whose sessions are all expired/missing and retention elapsed
    demo_users = list(
        db.scalars(
            select(User).where(
                User.is_demo.is_(True),
                User.user_id != "usr_demo_001",
                User.created_at < now - timedelta(hours=max(cfg.demo_session_ttl_hours, cfg.default_retention_hours)),
            )
        ).all()
    )
    for du in demo_users:
        active_ses = db.scalars(
            select(AuthSession).where(
                AuthSession.user_id == du.user_id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at >= now,
            )
        ).first()
        if active_ses is None:
            db.delete(du)
            demo_users_removed += 1

    stale_window_cutoff = int(time.time() // 60) - 5
    stale_rate_rows = list(
        db.scalars(
            select(RateLimitCounter).where(RateLimitCounter.window_id < stale_window_cutoff)
        ).all()
    )
    for row in stale_rate_rows:
        db.delete(row)

    if sessions_removed or uploads_cleaned or demo_users_removed or stale_rate_rows:
        db.flush()

    return {
        "sessionsRemoved": sessions_removed,
        "uploadsCleaned": uploads_cleaned,
        "demoUsersRemoved": demo_users_removed,
    }


def init_db(engine: Engine, session_factory: sessionmaker[Session]) -> None:
    """Create missing tables, apply safe additive migrations, and seed curated catalogue idempotently."""
    try:
        if engine.dialect.name == "postgresql":
            with engine.begin() as conn:
                conn.execute(text("SELECT pg_advisory_xact_lock(28414001)"))
                Base.metadata.create_all(bind=conn)
        else:
            Base.metadata.create_all(bind=engine)
        _apply_additive_migrations(engine)
    except IntegrityError as exc:
        existing_tables = set(inspect(engine).get_table_names())
        missing = set(Base.metadata.tables.keys()) - existing_tables
        if missing:
            logger.error(
                "Database schema initialization failed (%s: %s)",
                exc.__class__.__name__,
                sanitize_log_text(str(exc)),
            )
            raise
        _apply_additive_migrations(engine)
    except Exception as exc:
        logger.error(
            "Database schema initialization failed (%s: %s)",
            exc.__class__.__name__,
            sanitize_log_text(str(exc)),
        )
        raise

    from app.db.models import User
    from app.db.seed import seed_reference_catalogue

    try:
        with session_factory() as db:
            seed_reference_catalogue(db)
            db.commit()
    except IntegrityError:
        with session_factory() as db:
            if db.get(User, "usr_demo_001") is None:
                raise


def ensure_initialized(engine: Engine, session_factory: sessionmaker[Session]) -> None:
    """Ensure tables, additive migrations, and curated catalogue are initialized once per engine URL."""
    key = str(engine.url)
    if key in _initialized_engines:
        return
    init_db(engine, session_factory)
    _initialized_engines.add(key)


def reset_initialization_cache() -> None:
    _initialized_engines.clear()
