"""Generated Terraform artifact inspection, validation report, and ZIP download routes."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.db.repository import serialize_artifact_with_report
from app.schemas.domain import ArtifactResponse
from app.services.auth import AuthContext, get_current_auth, get_owned_artifact_or_raise
from app.services.terraform import build_artifact_zip

router = APIRouter(prefix="/v1/artifacts", tags=["artifacts"])


@router.get("/{artifact_id}/validation-report", response_model=ArtifactResponse)
def get_artifact_validation_report(
    artifact_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ArtifactResponse:
    artifact = get_owned_artifact_or_raise(db, artifact_id, auth.user)
    return serialize_artifact_with_report(db, artifact)


@router.get("/{artifact_id}/download")
def download_artifact_bundle(
    artifact_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> Response:
    artifact = get_owned_artifact_or_raise(db, artifact_id, auth.user)
    zip_bytes = build_artifact_zip(artifact)
    filename = f"{artifact.pattern_id}-review-only.zip"
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
