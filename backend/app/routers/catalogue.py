"""Curated service catalogue routes."""

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.services.catalogue import get_catalogue_overview

router = APIRouter(prefix="/v1/catalogue", tags=["catalogue"])


@router.get("")
def list_catalogue(
    provider: Optional[str] = Query(default=None),
    role: Optional[str] = Query(default=None),
    region: Optional[str] = Query(default=None),
    terraform_only: Optional[bool] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return bounded curated catalogue across AWS, Azure, and GCP."""
    return get_catalogue_overview(
        db=db,
        provider_code=provider,
        role=role,
        region_code=region,
        terraform_only=terraform_only,
        search=search,
    )
