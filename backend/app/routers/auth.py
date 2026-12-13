"""Authentication routes: registration, login, isolated demo sessions, current user, and logout."""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import enforce_rate_limit
from app.db.base import get_db
from app.db.migrations import cleanup_expired_records
from app.schemas.domain import (
    AuthLoginRequest,
    AuthMeResponse,
    AuthRegisterRequest,
    AuthSessionResponse,
)
from app.services.auth import (
    AuthContext,
    as_utc,
    create_isolated_demo_session,
    get_current_auth,
    login_user,
    register_user,
    revoke_session,
)

router = APIRouter(prefix="/v1/auth", tags=["auth"])


@router.post("/register", response_model=AuthSessionResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: AuthRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    """Register a new user account and issue a scoped bearer session."""
    settings = get_settings()
    enforce_rate_limit(
        request,
        bucket="auth_register",
        limit=settings.auth_rate_limit_per_minute,
        settings=settings,
    )
    cleanup_expired_records(db, settings)
    session_resp = register_user(db, settings, payload)
    db.commit()
    return session_resp


@router.post("/login", response_model=AuthSessionResponse)
def login(
    payload: AuthLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    """Authenticate an existing registered user and return a new bearer session."""
    settings = get_settings()
    enforce_rate_limit(
        request,
        bucket="auth_login",
        limit=settings.auth_rate_limit_per_minute,
        settings=settings,
    )
    cleanup_expired_records(db, settings)
    session_resp = login_user(db, settings, payload)
    db.commit()
    return session_resp


@router.post("/demo", response_model=AuthSessionResponse, status_code=status.HTTP_201_CREATED)
def start_demo_session(
    request: Request,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    """Create an isolated ephemeral demo user and session token."""
    settings = get_settings()
    enforce_rate_limit(
        request,
        bucket="auth_demo",
        limit=settings.demo_rate_limit_per_minute,
        settings=settings,
    )
    cleanup_expired_records(db, settings)
    session_resp = create_isolated_demo_session(db, settings)
    db.commit()
    return session_resp


@router.get("/me", response_model=AuthMeResponse)
def get_me(auth: AuthContext = Depends(get_current_auth)) -> AuthMeResponse:
    """Return currently authenticated user and session metadata."""
    return AuthMeResponse(
        userId=auth.user.user_id,
        email=auth.user.email,
        name=auth.user.name,
        isDemo=bool(auth.user.is_demo),
        sessionKind="demo" if auth.session.session_kind == "demo" else "user",
        expiresAt=as_utc(auth.session.expires_at),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> Response:
    """Revoke the active session token immediately."""
    revoke_session(db, auth.session)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
