"""Versioned requirement profile creation, provenance tracking, and confirmation gate."""

from datetime import datetime, timezone
import uuid

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.models import Project, RequirementProfile
from app.db.seed import DEMO_PROJECT_SEED
from app.schemas.domain import (
    RequirementProfileResponse,
    RequirementProfileUpsertRequest,
    ScoringWeights,
    WorkloadSpec,
)


def default_demo_workload() -> WorkloadSpec:
    return WorkloadSpec(**DEMO_PROJECT_SEED["workload"])


def default_demo_weights() -> ScoringWeights:
    return ScoringWeights(**DEMO_PROJECT_SEED["weights"])


def default_sources_map(mode: str = "demo-fixture") -> dict[str, str]:
    src = "demo-fixture" if mode == "sample" else "user-entered"
    return {
        "peakRequestsPerSecond": src,
        "storageGB": src,
        "monthlyEgressGB": src,
        "preferredCountry": src,
        "monthlyBudgetINR": src,
        "availabilityPreference": src,
        "security": "inferred" if mode != "manual" else "user-entered",
        "requiredCapabilities": "inferred" if mode != "manual" else "user-entered",
        "weights": "demo-fixture",
    }


def serialize_profile(profile: RequirementProfile) -> RequirementProfileResponse:
    regions = profile.regions_json or {}
    constraints = profile.constraints_json or {}
    workload_dict = dict(profile.workload_json or {})
    workload_dict.update(
        {
            "preferredCountry": regions.get("preferredCountry", "IN"),
            "preferredRegionLabel": regions.get(
                "preferredRegionLabel", "India region (where supported by fixture)"
            ),
            "monthlyBudgetINR": constraints.get("monthlyBudgetINR", 15000),
            "budgetIsHardConstraint": constraints.get("budgetIsHardConstraint", False),
            "availabilityPreference": constraints.get("availabilityPreference", "99.9%"),
            "availabilityMode": constraints.get("availabilityMode", "preference"),
            "maxProviders": constraints.get("maxProviders", 2),
            "allowedProviders": constraints.get("allowedProviders", ["aws", "azure", "gcp"]),
            "hybridMarginThreshold": constraints.get("hybridMarginThreshold", 5.0),
            "security": constraints.get("security", []),
            "requiredCapabilities": constraints.get("requiredCapabilities", []),
        }
    )
    try:
        workload = WorkloadSpec(**workload_dict)
        weights = ScoringWeights(**(profile.weights_json or {}))
    except ValidationError as exc:
        raise AppError(
            "CORRUPT_REQUIREMENT_PROFILE",
            "Stored requirement profile contains invalid workload or weight parameters.",
            status_code=500,
            details={"profileId": profile.profile_id},
        ) from exc

    return RequirementProfileResponse(
        profileId=profile.profile_id,
        projectId=profile.project_id,
        version=profile.version,
        isConfirmed=profile.is_confirmed,
        confirmedAt=profile.confirmed_at,
        workload=workload,
        weights=weights,
        sourcesMap=profile.sources_map_json or {},
        notes=profile.notes or "",
        createdAt=profile.created_at,
    )


def create_profile_version(
    db: Session,
    project: Project,
    payload: RequirementProfileUpsertRequest,
) -> RequirementProfile:
    """Create the next sequential versioned RequirementProfile for a project."""
    existing = db.scalars(
        select(RequirementProfile)
        .where(RequirementProfile.project_id == project.project_id)
        .order_by(RequirementProfile.version.desc())
    ).first()
    next_version = (existing.version + 1) if existing else 1

    w = payload.workload
    now = datetime.now(timezone.utc)
    profile = RequirementProfile(
        profile_id=f"prof_{uuid.uuid4().hex[:12]}",
        project_id=project.project_id,
        version=next_version,
        is_confirmed=payload.confirm,
        confirmed_at=now if payload.confirm else None,
        workload_json={
            "peakRequestsPerSecond": w.peakRequestsPerSecond,
            "storageGB": w.storageGB,
            "monthlyEgressGB": w.monthlyEgressGB,
        },
        regions_json={
            "preferredCountry": w.preferredCountry,
            "preferredRegionLabel": w.preferredRegionLabel,
        },
        constraints_json={
            "monthlyBudgetINR": w.monthlyBudgetINR,
            "budgetIsHardConstraint": w.budgetIsHardConstraint,
            "availabilityPreference": w.availabilityPreference,
            "availabilityMode": w.availabilityMode,
            "maxProviders": w.maxProviders,
            "allowedProviders": list(w.allowedProviders),
            "hybridMarginThreshold": w.hybridMarginThreshold,
            "security": list(w.security),
            "requiredCapabilities": list(w.requiredCapabilities),
        },
        weights_json=payload.weights.model_dump(),
        sources_map_json=payload.sourcesMap or default_sources_map(project.input_type),
        notes=payload.notes,
    )
    db.add(profile)
    project.status = "requirements_confirmed" if payload.confirm else "requirements_draft"
    db.flush()
    return profile


def get_confirmed_profile_or_raise(
    db: Session, project_id: str, version: int | None = None
) -> RequirementProfile:
    """Enforce confirmation gate before recommendation generation."""
    stmt = select(RequirementProfile).where(RequirementProfile.project_id == project_id)
    if version is not None:
        stmt = stmt.where(RequirementProfile.version == version)
    else:
        stmt = stmt.order_by(RequirementProfile.version.desc())

    profile = db.scalars(stmt).first()
    if profile is None:
        raise AppError(
            "PROFILE_NOT_FOUND",
            "No requirement profile exists for this project yet.",
            status_code=404,
        )
    if not profile.is_confirmed:
        raise AppError(
            "PROFILE_NOT_CONFIRMED",
            "Requirements profile must be explicitly confirmed before generating recommendations.",
            status_code=409,
            details={"profileVersion": profile.version},
        )
    return profile
