"""Thread-safe sliding-window rate limiter for auth, upload, and compute endpoints."""

from collections import defaultdict, deque
from threading import Lock
import time

from fastapi import Request

from app.core.config import Settings, get_settings
from app.core.errors import AppError


class SlidingWindowRateLimiter:
    """In-memory per-bucket sliding-window rate limiter with explicit Retry-After reporting."""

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


def enforce_rate_limit(
    request: Request,
    *,
    bucket: str,
    limit: int,
    subject: str | None = None,
    settings: Settings | None = None,
) -> None:
    """Check rate limit for the given request bucket when enabled."""
    cfg = settings or get_settings()
    if not cfg.rate_limit_enabled:
        return
    ident = subject or extract_client_identifier(request)
    _limiter.check(f"{bucket}:{ident}", limit=limit, window_seconds=60)
