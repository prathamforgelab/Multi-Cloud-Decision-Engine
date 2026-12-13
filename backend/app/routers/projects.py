"""Project lifecycle, intake, static analysis, requirements, and recommendations routes."""

from typing import Any

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import enforce_rate_limit
from app.db.base import get_db
from app.db.models import AnalysisRun, Architecture, Finding, Project, RequirementProfile, Source
from app.db.repository import (
    create_project_record,
    get_project_detail,
    get_project_summary,
    load_or_reset_demo_project,
    record_source_and_analysis,
    seed_sample_for_project,
    serialize_analysis_run,
    serialize_architecture,
    serialize_profile,
)
from app.db.seed import SAMPLE_REPO_FILES
from app.schemas.domain import (
    AnalysisRunResponse,
    ArchitectureCandidateResponse,
    FindingResponse,
    FindingUpdateRequest,
    GitHubImportRequest,
    ImportJobResponse,
    ProjectCreateRequest,
    ProjectDetailResponse,
    ProjectSummaryResponse,
    RecommendationRunRequest,
    RecommendationSetResponse,
    RequirementProfileResponse,
    RequirementProfileUpsertRequest,
)
from app.services.auth import AuthContext, get_current_auth, get_owned_project_or_raise
from app.services.engine import generate_recommendations
from app.services.intake import fetch_github_readonly, inspect_zip_bytes
from app.services.requirements import create_profile_version, get_confirmed_profile_or_raise

router = APIRouter(prefix="/v1", tags=["projects"])


@router.post("/demo/load", response_model=ProjectDetailResponse, status_code=status.HTTP_201_CREATED)
def load_demo_project(
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ProjectDetailResponse:
    """Create or reset a user-isolated seeded demo project for offline demonstration."""
    settings = get_settings()
    enforce_rate_limit(
        request,
        bucket="project_write",
        limit=settings.write_rate_limit_per_minute,
        subject=auth.user.user_id,
        settings=settings,
    )
    return load_or_reset_demo_project(db, settings, user_id=auth.user.user_id)


@router.get("/projects", response_model=list[ProjectSummaryResponse])
def list_projects(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[ProjectSummaryResponse]:
    projects = list(
        db.scalars(
            select(Project)
            .where(Project.user_id == auth.user.user_id)
            .order_by(Project.updated_at.desc())
        ).all()
    )
    return [get_project_summary(db, p) for p in projects]


@router.post("/projects", response_model=ProjectDetailResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreateRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ProjectDetailResponse:
    settings = get_settings()
    enforce_rate_limit(
        request,
        bucket="project_write",
        limit=settings.write_rate_limit_per_minute,
        subject=auth.user.user_id,
        settings=settings,
    )
    project = create_project_record(
        db=db,
        settings=settings,
        user_id=auth.user.user_id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        input_type=payload.inputType,
    )
    if payload.inputType == "sample":
        seed_sample_for_project(db, project)
    db.commit()
    return get_project_detail(db, project.project_id)


@router.get("/projects/{project_id}", response_model=ProjectDetailResponse)
def get_project(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ProjectDetailResponse:
    get_owned_project_or_raise(db, project_id, auth.user)
    return get_project_detail(db, project_id)


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> Response:
    project = get_owned_project_or_raise(db, project_id, auth.user)
    db.delete(project)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/projects/{project_id}/imports/github", response_model=ImportJobResponse)
def import_github(
    project_id: str,
    payload: GitHubImportRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ImportJobResponse:
    project = get_owned_project_or_raise(db, project_id, auth.user)
    settings = get_settings()
    enforce_rate_limit(
        request,
        bucket="project_import",
        limit=settings.write_rate_limit_per_minute,
        subject=auth.user.user_id,
        settings=settings,
    )

    if payload.mode == "sample":
        source, run = seed_sample_for_project(db, project)
        project.input_type = "github"
        source.kind = "github"
        source.repo_ref = "sample-github://prathamforgelab/sample-rest-api-platform@main"
    else:
        if not payload.repoUrl:
            raise AppError(
                "MISSING_GITHUB_URL",
                "Provide a public GitHub repository URL or select the bundled sample GitHub import.",
                status_code=400,
            )
        fetched = fetch_github_readonly(
            repo_url=payload.repoUrl,
            branch=payload.branch,
            token=payload.readOnlyToken,
            settings=settings,
        )
        project.input_type = "github"
        source, run = record_source_and_analysis(
            db=db,
            project=project,
            kind="github",
            inspected_files=fetched["inspectedFiles"],
            inventory=fetched["inventory"],
            safety_checks=fetched["safetyChecks"],
            byte_size=fetched["byteSize"],
            file_count=fetched["fileCount"],
            repo_ref=fetched["repoRef"],
        )

    db.commit()
    return ImportJobResponse(
        jobId=f"job_{source.source_id}",
        projectId=project.project_id,
        status="completed",
        source=get_project_detail(db, project.project_id).latestSource,  # type: ignore[arg-type]
        analysisRun=serialize_analysis_run(db, run, source),
    )


@router.post("/projects/{project_id}/imports/zip", response_model=ImportJobResponse)
async def import_zip(
    project_id: str,
    request: Request,
    file: UploadFile = File(...),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ImportJobResponse:
    project = get_owned_project_or_raise(db, project_id, auth.user)
    settings = get_settings()
    enforce_rate_limit(
        request,
        bucket="project_import",
        limit=settings.write_rate_limit_per_minute,
        subject=auth.user.user_id,
        settings=settings,
    )

    filename = file.filename or "upload.zip"
    if not filename.lower().endswith(".zip"):
        raise AppError(
            "INVALID_FILE_TYPE",
            "Only .zip archives are accepted by ZIP intake.",
            status_code=400,
        )

    # Read bounded bytes (+1 byte sentinel to reject oversized archives cleanly)
    max_bytes = settings.effective_max_direct_zip_bytes
    raw_bytes = await file.read(max_bytes + 1)
    if len(raw_bytes) > max_bytes:
        raise AppError(
            "ARCHIVE_TOO_LARGE",
            f"Archive exceeds direct upload cap of {settings.effective_max_direct_zip_mb:g} MB.",
            status_code=413,
            details={"maxDirectUploadMB": settings.effective_max_direct_zip_mb},
        )

    inspected = inspect_zip_bytes(raw_bytes, settings)
    project.input_type = "zip"
    source, run = record_source_and_analysis(
        db=db,
        project=project,
        kind="zip",
        inspected_files=inspected["inspectedFiles"],
        inventory=inspected["inventory"],
        safety_checks=inspected["safetyChecks"],
        byte_size=inspected["byteSize"],
        file_count=inspected["fileCount"],
        repo_ref=filename,
        archive_hash=inspected["archiveHash"],
    )
    db.commit()
    detail = get_project_detail(db, project.project_id)
    return ImportJobResponse(
        jobId=f"job_{source.source_id}",
        projectId=project.project_id,
        status="completed",
        source=detail.latestSource,  # type: ignore[arg-type]
        analysisRun=serialize_analysis_run(db, run, source),
    )


@router.get("/projects/{project_id}/analysis-runs/{run_id}", response_model=AnalysisRunResponse)
def get_analysis_run(
    project_id: str,
    run_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> AnalysisRunResponse:
    get_owned_project_or_raise(db, project_id, auth.user)
    if run_id == "latest":
        run = db.scalars(
            select(AnalysisRun)
            .where(AnalysisRun.project_id == project_id)
            .order_by(AnalysisRun.created_at.desc())
        ).first()
    else:
        run = db.scalars(
            select(AnalysisRun).where(
                AnalysisRun.project_id == project_id, AnalysisRun.run_id == run_id
            )
        ).first()

    if run is None:
        raise AppError("ANALYSIS_RUN_NOT_FOUND", "No analysis run found for this project.", status_code=404)

    source = db.get(Source, run.source_id) if run.source_id else None
    return serialize_analysis_run(db, run, source)


@router.patch("/projects/{project_id}/findings/{finding_id}", response_model=FindingResponse)
def update_finding(
    project_id: str,
    finding_id: str,
    payload: FindingUpdateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> FindingResponse:
    get_owned_project_or_raise(db, project_id, auth.user)
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise AppError("FINDING_NOT_FOUND", f"Finding '{finding_id}' was not found.", status_code=404)
    run = db.get(AnalysisRun, finding.run_id)
    if run is None or run.project_id != project_id:
        raise AppError("FINDING_NOT_FOUND", "Finding does not belong to this project.", status_code=404)

    finding.user_status = payload.userStatus
    if payload.label:
        finding.label = payload.label.strip()
    if payload.capability:
        finding.capability = payload.capability
    if payload.editedNotes is not None:
        finding.edited_notes = payload.editedNotes.strip()
    db.commit()

    run_dto = serialize_analysis_run(db, run)
    match = next(f for f in run_dto.findings if f.findingId == finding_id)
    return match


@router.get("/projects/{project_id}/requirement-profiles", response_model=list[RequirementProfileResponse])
def list_requirement_profiles(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[RequirementProfileResponse]:
    get_owned_project_or_raise(db, project_id, auth.user)
    profiles = list(
        db.scalars(
            select(RequirementProfile)
            .where(RequirementProfile.project_id == project_id)
            .order_by(RequirementProfile.version.desc())
        ).all()
    )
    return [serialize_profile(p) for p in profiles]


@router.put("/projects/{project_id}/requirement-profiles", response_model=RequirementProfileResponse)
def upsert_requirement_profile(
    project_id: str,
    payload: RequirementProfileUpsertRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> RequirementProfileResponse:
    project = get_owned_project_or_raise(db, project_id, auth.user)
    settings = get_settings()
    enforce_rate_limit(
        request,
        bucket="project_write",
        limit=settings.write_rate_limit_per_minute,
        subject=auth.user.user_id,
        settings=settings,
    )
    profile = create_profile_version(db, project, payload)
    db.commit()
    return serialize_profile(profile)


@router.post("/projects/{project_id}/recommendations", response_model=RecommendationSetResponse)
def run_recommendations(
    project_id: str,
    request: Request,
    payload: RecommendationRunRequest | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> RecommendationSetResponse:
    project = get_owned_project_or_raise(db, project_id, auth.user)
    settings = get_settings()
    enforce_rate_limit(
        request,
        bucket="project_compute",
        limit=settings.write_rate_limit_per_minute,
        subject=auth.user.user_id,
        settings=settings,
    )
    req = payload or RecommendationRunRequest()
    profile = get_confirmed_profile_or_raise(db, project_id, req.profileVersion)

    # Check if top architecture existed prior to recalculation
    prev_top = req.previousTopArchitectureName
    if prev_top is None:
        existing_top = db.scalars(
            select(Architecture)
            .where(Architecture.project_id == project_id, Architecture.feasible.is_(True))
            .order_by(Architecture.rank_position.asc())
        ).first()
        if existing_top:
            prev_top = existing_top.name

    rec_set = generate_recommendations(
        db=db,
        project_id=project_id,
        profile=profile,
        weights_override=req.weightsOverride,
        previous_top_name=prev_top,
    )
    project.status = "recommended"
    db.commit()
    return rec_set


@router.get("/projects/{project_id}/architectures", response_model=list[ArchitectureCandidateResponse])
def list_architectures(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[ArchitectureCandidateResponse]:
    get_owned_project_or_raise(db, project_id, auth.user)
    archs = list(
        db.scalars(
            select(Architecture)
            .where(Architecture.project_id == project_id)
            .order_by(Architecture.feasible.desc(), Architecture.rank_position.asc())
        ).all()
    )
    return [serialize_architecture(db, a, include_graph=True) for a in archs]


@router.get("/demo/sample-files")
def get_sample_file_preview() -> dict[str, Any]:
    """Read-only preview metadata of the bundled synthetic sample repository."""
    return {
        "repoName": "sample-rest-api-platform",
        "files": list(SAMPLE_REPO_FILES.keys()),
        "notice": "Synthetic offline fixture only; never executed.",
    }
