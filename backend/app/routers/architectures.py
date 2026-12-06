"""Architecture graph and Terraform generation routes."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.base import get_db
from app.db.models import Architecture
from app.db.repository import serialize_architecture_graph
from app.schemas.domain import (
    ArchitectureGraphResponse,
    ArtifactResponse,
    TerraformGenerateRequest,
)
from app.services.terraform import generate_terraform_artifact

router = APIRouter(prefix="/v1/architectures", tags=["architectures"])


@router.get("/{architecture_id}/graph", response_model=ArchitectureGraphResponse)
def get_architecture_graph(
    architecture_id: str, db: Session = Depends(get_db)
) -> ArchitectureGraphResponse:
    arch = db.get(Architecture, architecture_id)
    if arch is None:
        raise AppError(
            "ARCHITECTURE_NOT_FOUND",
            f"Architecture '{architecture_id}' was not found.",
            status_code=404,
        )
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
    payload: TerraformGenerateRequest | None = None,
    db: Session = Depends(get_db),
) -> ArtifactResponse:
    arch = db.get(Architecture, architecture_id)
    if arch is None:
        raise AppError(
            "ARCHITECTURE_NOT_FOUND",
            f"Architecture '{architecture_id}' was not found.",
            status_code=404,
        )
    req = payload or TerraformGenerateRequest()
    artifact = generate_terraform_artifact(db, arch, project_slug=req.projectSlug)
    db.commit()
    return artifact
