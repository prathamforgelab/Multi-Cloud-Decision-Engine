"""Shared database-backed rate limiter for serverless multi-instance consistency, with memory fallback."""

from collections import defaultdict, deque
from datetime import datetime, timezone
import logging
from threading import Lock
import time

from fastapi import Request
from sqlalchemy import case
from sqlalchemy.dialects import postgresql, sqlite

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import sanitize_log_text

logger = logging.getLogger(__name__)


class SlidingWindowRateLimiter:
    """In-memory per-bucket sliding-window rate limiter used only when no database is configured."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        if limit <= 0:
            return
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._events[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(bucket[0] + window_seconds - now) + 1)
                raise AppError(
                    "RATE_LIMIT_EXCEEDED",
                    "Too many requests. Please wait before retrying.",
                    status_code=429,
                    details={"retryAfterSeconds": retry_after},
                    headers={"Retry-After": str(retry_after)},
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


_limiter = SlidingWindowRateLimiter()


def get_rate_limiter() -> SlidingWindowRateLimiter:
    return _limiter


def reset_rate_limiter() -> None:
    _limiter.reset()


def extract_client_identifier(request: Request) -> str:
    """Determine client IP safely from Vercel/proxy headers or socket client."""
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        # Use left-most client hop appended by edge proxy.
        first_hop = forwarded.split(",")[0].strip()
        if first_hop:
            return first_hop
    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _enforce_db_rate_limit(
    bucket_key: str,
    limit: int,
    window_seconds: int,
    settings: Settings,
) -> bool:
    """Atomically increment per-window counter in PostgreSQL/SQLite so all instances share limits.

    Returns True when enforced via DB, or False if DB is unconfigured.
    Raises AppError(429) immediately when limit is exceeded.
    """
    from app.db.base import get_engine_and_sessionmaker
    from app.db.migrations import ensure_initialized
    from app.db.models import RateLimitCounter

    engine, factory, dialect = get_engine_and_sessionmaker(settings)
    if engine is None or factory is None:
        return False

    ensure_initialized(engine, factory)
    now_ts = time.time()
    window_id = int(now_ts // window_seconds)
    now_dt = datetime.now(timezone.utc)

    insert_fn = postgresql.insert if dialect == "postgresql" else sqlite.insert
    stmt = (
        insert_fn(RateLimitCounter)
        .values(
            bucket_key=bucket_key[:200],
            window_id=window_id,
            request_count=1,
            updated_at=now_dt,
        )
        .on_conflict_do_update(
            index_elements=[RateLimitCounter.bucket_key],
            set_={
                "request_count": case(
                    (RateLimitCounter.window_id == window_id, RateLimitCounter.request_count + 1),
                    else_=1,
                ),
                "window_id": window_id,
                "updated_at": now_dt,
            },
        )
        .returning(RateLimitCounter.request_count)
    )

    try:
        with factory() as db:
            current_count = int(db.execute(stmt).scalar_one())
            db.commit()
    except Exception as exc:
        logger.warning(
            "Database rate-limit counter fallback triggered (%s: %s)",
            exc.__class__.__name__,
            sanitize_log_text(str(exc)),
        )
        return False

    if current_count > limit:
        retry_after = max(1, (window_id + 1) * window_seconds - int(now_ts))
        raise AppError(
            "RATE_LIMIT_EXCEEDED",
            "Too many requests. Please wait before retrying.",
            status_code=429,
            details={"retryAfterSeconds": retry_after},
            headers={"Retry-After": str(retry_after)},
        )
    return True


def enforce_rate_limit(
    request: Request,
    *,
    bucket: str,
    limit: int,
    subject: str | None = None,
    settings: Settings | None = None,
) -> None:
    """Enforce shared DB-backed rate limits across serverless instances (memory fallback if no DB)."""
    cfg = settings or get_settings()
    if not cfg.rate_limit_enabled or limit <= 0:
        return
    ident = subject or extract_client_identifier(request)
    full_key = f"{bucket}:{ident}"
    if _enforce_db_rate_limit(full_key, limit=limit, window_seconds=60, settings=cfg):
        return
    _limiter.check(full_key, limit=limit, window_seconds=60)
