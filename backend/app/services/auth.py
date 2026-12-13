"""Authentication, session management, isolated demo sessions, and ownership enforcement."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import uuid

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import (
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.db.base import get_db
from app.db.models import Architecture, Artifact, AuthSession, Project, User
from app.schemas.domain import (
    AuthLoginRequest,
    AuthRegisterRequest,
    AuthSessionResponse,
    AuthUserResponse,
)

_bearer_scheme = HTTPBearer(auto_error=False)


def as_utc(dt: datetime) -> datetime:
    """Normalize SQLite naive UTC datetimes to timezone-aware UTC for safe comparison."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class AuthContext:
    user: User
    session: AuthSession


def _serialize_user(user: User) -> AuthUserResponse:
    return AuthUserResponse(
        userId=user.user_id,
        email=user.email,
        name=user.name,
        isDemo=bool(user.is_demo),
    )


def _issue_session(
    db: Session,
    user: User,
    *,
    session_kind: str,
    ttl_hours: int,
) -> AuthSessionResponse:
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=ttl_hours)
    raw_token, token_hash = generate_session_token()
    session = AuthSession(
        session_id=f"ses_{uuid.uuid4().hex[:16]}",
        user_id=user.user_id,
        token_hash=token_hash,
        session_kind=session_kind,
        expires_at=expires_at,
        created_at=now,
        last_seen_at=now,
    )
    db.add(session)
    db.flush()
    return AuthSessionResponse(
        accessToken=raw_token,
        expiresAt=expires_at,
        sessionKind="demo" if session_kind == "demo" else "user",
        user=_serialize_user(user),
    )


def register_user(db: Session, settings: Settings, payload: AuthRegisterRequest) -> AuthSessionResponse:
    """Register a new standard user account and start an authenticated session."""
    existing = db.scalars(select(User).where(User.email == payload.email)).first()
    if existing is not None:
        raise AppError(
            "EMAIL_ALREADY_REGISTERED",
            "An account with this email address already exists.",
            status_code=409,
        )

    user = User(
        user_id=f"usr_{uuid.uuid4().hex[:12]}",
        email=payload.email,
        name=payload.name,
        password_hash=hash_password(payload.password),
        is_demo=False,
        is_active=True,
    )
    db.add(user)
    db.flush()
    return _issue_session(db, user, session_kind="user", ttl_hours=settings.session_ttl_hours)


def login_user(db: Session, settings: Settings, payload: AuthLoginRequest) -> AuthSessionResponse:
    """Authenticate an existing registered user with constant-time password verification."""
    user = db.scalars(select(User).where(User.email == payload.email)).first()
    valid = verify_password(payload.password, user.password_hash if user else None)
    if user is None or user.is_demo or not user.is_active or not valid:
        raise AppError(
            "INVALID_CREDENTIALS",
            "Invalid email or password.",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _issue_session(db, user, session_kind="user", ttl_hours=settings.session_ttl_hours)


def create_isolated_demo_session(db: Session, settings: Settings) -> AuthSessionResponse:
    """Create a dedicated, isolated demo user and session rather than sharing mutable state."""
    suffix = uuid.uuid4().hex[:12]
    demo_user = User(
        user_id=f"usr_demo_{suffix}",
        email=f"demo-{suffix}@session.local",
        name="Isolated Demo Session",
        password_hash=None,
        is_demo=True,
        is_active=True,
    )
    db.add(demo_user)
    db.flush()
    return _issue_session(
        db,
        demo_user,
        session_kind="demo",
        ttl_hours=settings.demo_session_ttl_hours,
    )


def revoke_session(db: Session, session: AuthSession) -> None:
    """Immediately revoke an active session token."""
    session.revoked_at = datetime.now(timezone.utc)
    db.flush()


def get_current_auth(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthContext:
    """FastAPI dependency verifying bearer token, session revocation, and expiration."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials.strip():
        raise AppError(
            "AUTHENTICATION_REQUIRED",
            "Authentication required. Sign in, register, or start an isolated demo session.",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_hash = hash_session_token(credentials.credentials.strip())
    session = db.scalars(select(AuthSession).where(AuthSession.token_hash == token_hash)).first()
    if session is None:
        raise AppError(
            "INVALID_SESSION",
            "Invalid session token.",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
    if session.revoked_at is not None:
        raise AppError(
            "SESSION_REVOKED",
            "Session has been signed out. Please sign in again.",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
    now = datetime.now(timezone.utc)
    if as_utc(session.expires_at) <= now:
        raise AppError(
            "SESSION_EXPIRED",
            "Session has expired. Please sign in again.",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise AppError(
            "INVALID_SESSION",
            "Account associated with this session is unavailable.",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )

    if (now - as_utc(session.last_seen_at)).total_seconds() >= 60:
        session.last_seen_at = now
        db.commit()

    return AuthContext(user=user, session=session)


def get_owned_project_or_raise(db: Session, project_id: str, current_user: User) -> Project:
    """Load a project and strictly enforce ownership regardless of whether ID is known."""
    project = db.get(Project, project_id)
    if project is None:
        raise AppError("PROJECT_NOT_FOUND", f"Project '{project_id}' was not found.", status_code=404)
    if project.user_id != current_user.user_id:
        raise AppError(
            "FORBIDDEN",
            "You do not have permission to access this project.",
            status_code=403,
        )
    return project


def get_owned_architecture_or_raise(db: Session, architecture_id: str, current_user: User) -> Architecture:
    """Load an architecture candidate and enforce parent project ownership."""
    arch = db.get(Architecture, architecture_id)
    if arch is None:
        raise AppError(
            "ARCHITECTURE_NOT_FOUND",
            f"Architecture '{architecture_id}' was not found.",
            status_code=404,
        )
    project = db.get(Project, arch.project_id)
    if project is None or project.user_id != current_user.user_id:
        raise AppError(
            "FORBIDDEN",
            "You do not have permission to access this architecture.",
            status_code=403,
        )
    return arch


def get_owned_artifact_or_raise(db: Session, artifact_id: str, current_user: User) -> Artifact:
    """Load a generated Terraform artifact and enforce parent project ownership."""
    artifact = db.get(Artifact, artifact_id)
    if artifact is None:
        raise AppError(
            "ARTIFACT_NOT_FOUND",
            f"Artifact '{artifact_id}' was not found.",
            status_code=404,
        )
    project = db.get(Project, artifact.project_id)
    if project is None or project.user_id != current_user.user_id:
        raise AppError(
            "FORBIDDEN",
            "You do not have permission to access this artifact.",
            status_code=403,
        )
    return artifact
