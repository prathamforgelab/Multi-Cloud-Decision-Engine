"""Password hashing, CSPRNG session tokens, and secret-safe sanitization helpers."""

import base64
import hashlib
import hmac
import re
import secrets

PASSWORD_HASH_ALGORITHM = "pbkdf2_sha256"  # noqa: S105
PASSWORD_HASH_ITERATIONS = 600_000
SALT_BYTES = 16
SESSION_TOKEN_PREFIX = "mcde_ses_"  # noqa: S105

# Precomputed dummy hash for constant-time login mitigation when user email does not exist.
_DUMMY_PASSWORD_HASH = (
    "pbkdf2_sha256$600000$"
    + base64.urlsafe_b64encode(b"0" * SALT_BYTES).decode("ascii")
    + "$"
    + base64.urlsafe_b64encode(
        hashlib.pbkdf2_hmac("sha256", b"dummy-password", b"0" * SALT_BYTES, PASSWORD_HASH_ITERATIONS)
    ).decode("ascii")
)

_SECRET_LOG_RE = re.compile(
    r"(postgres(?:ql)?://[^\s]+|vercel_blob_rw_[^\s]+|mcde_ses_[^\s]+|gh[pousr]_[A-Za-z0-9_]+|Bearer\s+[A-Za-z0-9\-_.]+)",
    re.IGNORECASE,
)


def hash_password(password: str, *, iterations: int = PASSWORD_HASH_ITERATIONS) -> str:
    """Hash a user password using PBKDF2-HMAC-SHA256 with a per-user CSPRNG salt."""
    salt = secrets.token_bytes(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    salt_b64 = base64.urlsafe_b64encode(salt).decode("ascii")
    digest_b64 = base64.urlsafe_b64encode(digest).decode("ascii")
    return f"{PASSWORD_HASH_ALGORITHM}${iterations}${salt_b64}${digest_b64}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash in constant time."""
    candidate_hash = stored_hash or _DUMMY_PASSWORD_HASH
    parts = candidate_hash.split("$")
    if len(parts) != 4 or parts[0] != PASSWORD_HASH_ALGORITHM:
        return False
    try:
        iterations = int(parts[1])
        if iterations < 100_000:
            return False
        salt = base64.urlsafe_b64decode(parts[2].encode("ascii"))
        expected = base64.urlsafe_b64decode(parts[3].encode("ascii"))
    except Exception:
        return False

    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    is_valid = hmac.compare_digest(actual, expected)
    return bool(stored_hash) and is_valid


def generate_session_token() -> tuple[str, str]:
    """Generate a high-entropy bearer token and its SHA-256 storage hash."""
    raw_token = f"{SESSION_TOKEN_PREFIX}{secrets.token_urlsafe(32)}"
    return raw_token, hash_session_token(raw_token)


def hash_session_token(raw_token: str) -> str:
    """Hash a raw session bearer token before database lookup or persistence."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def sanitize_log_text(message: str) -> str:
    """Strip connection strings, session tokens, or API tokens from error log messages."""
    return _SECRET_LOG_RE.sub("[REDACTED]", message)
