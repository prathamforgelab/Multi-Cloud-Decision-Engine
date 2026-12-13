"""Architecture graph and Terraform generation routes."""

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import enforce_rate_limit
from app.db.base import get_db
from app.db.repository import serialize_architecture_graph
from app.schemas.domain import (
    ArchitectureGraphResponse,
    ArtifactResponse,
    TerraformGenerateRequest,
)
from app.services.auth import AuthContext, get_current_auth, get_owned_architecture_or_raise
from app.services.terraform import generate_terraform_artifact

router = APIRouter(prefix="/v1/architectures", tags=["architectures"])


@router.get("/{architecture_id}/graph", response_model=ArchitectureGraphResponse)
def get_architecture_graph(
    architecture_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ArchitectureGraphResponse:
    arch = get_owned_architecture_or_raise(db, architecture_id, auth.user)
    if not arch.feasible:
        raise AppError(
            "ARCHITECTURE_EXCLUDED",
            "Excluded architectures do not have a deployable topology graph.",
            status_code=409,
        )
    return serialize_architecture_graph(db, arch)


@router.post(
    "/{architecture_id}/terraform",
    response_model=ArtifactResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_terraform(
    architecture_id: str,
    request: Request,
    payload: TerraformGenerateRequest | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ArtifactResponse:
    arch = get_owned_architecture_or_raise(db, architecture_id, auth.user)
    settings = get_settings()
    enforce_rate_limit(
        request,
        bucket="terraform_generate",
        limit=settings.write_rate_limit_per_minute,
        subject=auth.user.user_id,
        settings=settings,
    )
    req = payload or TerraformGenerateRequest()
    artifact = generate_terraform_artifact(db, arch, project_slug=req.projectSlug)
    db.commit()
    return artifact
