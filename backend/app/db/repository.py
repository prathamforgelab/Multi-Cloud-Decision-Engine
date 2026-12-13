"""Repository functions translating ORM entities into API DTOs and managing project lifecycle."""

from datetime import datetime, timedelta, timezone
from typing import Any, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.db.models import (
    AnalysisRun,
    ArchEdge,
    ArchNode,
    Architecture,
    Artifact,
    Component,
    Explanation,
    Finding,
    Project,
    RequirementProfile,
    ScoreDimension,
    Source,
    ValidationReport,
)
from app.db.seed import DEMO_PROJECT_SEED, PRICE_DISCLAIMER, SAMPLE_REPO_FILES
from app.schemas.domain import (
    AnalysisRunResponse,
    ArchitectureCandidateResponse,
    ArchitectureGraphResponse,
    ArtifactResponse,
    CostLineItem,
    ExplanationResponse,
    FileInventoryEntry,
    FindingResponse,
    GraphEdge,
    GraphNode,
    GraphPosition,
    ProjectDetailResponse,
    ProjectSummaryResponse,
    RequirementProfileUpsertRequest,
    SafetyCheckResult,
    ScoreDimensionResponse,
    SourceSummary,
    ValidationCheckItem,
    ValidationReportResponse,
)
from app.services.analyzer import ANALYZER_VERSION, analyze_files
from app.services.engine import DIMENSION_LABELS, DIMENSION_ORDER
from app.services.graph import EDGE_ORDER, ROLE_ORDER
from app.services.requirements import (
    create_profile_version,
    default_demo_weights,
    default_demo_workload,
    default_sources_map,
    serialize_profile,
)


def serialize_source(source: Source) -> SourceSummary:
    inv = [FileInventoryEntry(**entry) for entry in (source.inventory_json or {}).get("files", [])]
    checks = [SafetyCheckResult(**chk) for chk in (source.safety_report_json or {}).get("checks", [])]
    return SourceSummary(
        sourceId=source.source_id,
        projectId=source.project_id,
        kind=source.kind,
        repoRef=source.repo_ref,
        archiveHash=source.archive_hash,
        byteSize=source.byte_size,
        fileCount=source.file_count,
        status=source.status,
        inventory=inv,
        safetyChecks=checks,
        createdAt=source.created_at,
    )


def serialize_analysis_run(
    db: Session, run: AnalysisRun, source: Optional[Source] = None
) -> AnalysisRunResponse:
    components = {
        c.component_id: c
        for c in db.scalars(select(Component).where(Component.run_id == run.run_id)).all()
    }
    findings = list(
        db.scalars(
            select(Finding).where(Finding.run_id == run.run_id).order_by(Finding.confidence.desc())
        ).all()
    )
    finding_dtos = [
        FindingResponse(
            findingId=f.finding_id,
            componentId=f.component_id,
            componentName=components[f.component_id].name if f.component_id in components else f.label,
            capability=f.capability,  # type: ignore[arg-type]
            label=f.label,
            evidencePath=f.evidence_path,
            evidenceExcerptSanitized=f.evidence_excerpt_sanitized,
            confidence=f.confidence,
            ruleId=f.rule_id,
            analyzerVersion=f.analyzer_version,
            userStatus=f.user_status,  # type: ignore[arg-type]
            warning=f.warning,
            editedNotes=f.edited_notes,
        )
        for f in findings
    ]
    return AnalysisRunResponse(
        runId=run.run_id,
        projectId=run.project_id,
        sourceId=run.source_id,
        analyzerVersion=run.analyzer_version,
        status=run.status,
        summary=run.summary_json or {},
        findings=finding_dtos,
        source=serialize_source(source) if source else None,
        createdAt=run.created_at,
    )


def serialize_architecture_graph(db: Session, arch: Architecture) -> ArchitectureGraphResponse:
    nodes = list(
        db.scalars(select(ArchNode).where(ArchNode.architecture_id == arch.architecture_id)).all()
    )
    nodes.sort(key=lambda n: (ROLE_ORDER.get(n.role, 99), n.stable_id))
    edges = list(
        db.scalars(select(ArchEdge).where(ArchEdge.architecture_id == arch.architecture_id)).all()
    )
    edges.sort(key=lambda e: (EDGE_ORDER.get(e.stable_id, 99), e.stable_id))
    return ArchitectureGraphResponse(
        architectureId=arch.architecture_id,
        architectureName=arch.name,
        providers=list(arch.providers_json or []),  # type: ignore[arg-type]
        hybrid=arch.hybrid,
        nodes=[
            GraphNode(
                id=n.stable_id,
                role=n.role,  # type: ignore[arg-type]
                provider=n.provider,  # type: ignore[arg-type]
                serviceId=n.service_id,
                serviceName=n.service_name,
                label=n.label,
                region=n.region,
                position=GraphPosition(x=n.position_x, y=n.position_y, z=n.position_z),
                attributes=n.attributes_json or {},
            )
            for n in nodes
        ],
        edges=[
            GraphEdge(
                id=e.stable_id,
                source=e.source_node_id,
                target=e.target_node_id,
                label=e.label,
                relationship=e.relationship_type,
                protocol=e.protocol,
                dataClass=e.data_class,
                crossesProviderBoundary=e.crosses_boundary,
                egressNote=e.egress_note,
            )
            for e in edges
        ],
    )


def serialize_architecture(db: Session, arch: Architecture, include_graph: bool = True) -> ArchitectureCandidateResponse:
    dims = list(
        db.scalars(
            select(ScoreDimension).where(ScoreDimension.architecture_id == arch.architecture_id)
        ).all()
    )
    dims.sort(key=lambda d: (DIMENSION_ORDER.get(d.dimension, 99), d.dimension))
    total_raw_weight = sum(d.weight for d in dims) or 100.0
    dim_dtos = [
        ScoreDimensionResponse(
            dimension=d.dimension,
            label=DIMENSION_LABELS.get(d.dimension, d.dimension),
            rawWeight=d.weight,
            normalizedWeight=round(d.weight / total_raw_weight, 4),
            rawValue=d.raw_value,
            unit=d.unit,
            normalizedScore=d.normalized_score,
            weightedContribution=d.weighted_contribution,
            reasonText=d.reason_text,
        )
        for d in dims
    ]
    exps = list(
        db.scalars(
            select(Explanation).where(Explanation.architecture_id == arch.architecture_id)
        ).all()
    )
    kind_order = {"ranking": 0, "sensitivity": 1, "tradeoff": 2, "exclusion": 3}
    exps.sort(key=lambda e: (kind_order.get(e.kind, 99), e.reason_code))
    graph = serialize_architecture_graph(db, arch) if (include_graph and arch.feasible) else None
    return ArchitectureCandidateResponse(
        architectureId=arch.architecture_id,
        projectId=arch.project_id,
        profileId=arch.profile_id,
        profileVersion=arch.profile_version,
        name=arch.name,
        providers=list(arch.providers_json or []),  # type: ignore[arg-type]
        hybrid=arch.hybrid,
        feasible=arch.feasible,
        totalScore=arch.total_score,
        rankPosition=arch.rank_position,
        estimateStatus="complete" if arch.estimate_status == "complete" else "incomplete",
        monthlyCostINR=arch.monthly_cost_inr,
        monthlyCostMinINR=arch.monthly_cost_min_inr,
        monthlyCostMaxINR=arch.monthly_cost_max_inr,
        costDisclaimer=PRICE_DISCLAIMER,
        costBreakdown=[CostLineItem(**li) for li in (arch.cost_breakdown_json or [])],
        scoreDimensions=dim_dtos,
        explanations=[
            ExplanationResponse(kind=e.kind, reasonCode=e.reason_code, explanation=e.explanation)
            for e in exps
        ],
        warnings=list(arch.warnings_json or []),
        assumptions=list(arch.assumptions_json or []),
        sensitivityNotes=list(arch.sensitivity_notes_json or []),
        patternId=arch.pattern_id,
        graph=graph,
    )


def record_source_and_analysis(
    db: Session,
    project: Project,
    kind: str,
    inspected_files: dict[str, str],
    inventory: list[dict[str, Any]],
    safety_checks: list[dict[str, Any]],
    byte_size: int,
    file_count: int,
    repo_ref: Optional[str] = None,
    archive_hash: Optional[str] = None,
) -> tuple[Source, AnalysisRun]:
    """Persist Source metadata, Component records, and sanitized Findings for a project."""
    source_id = f"src_{uuid.uuid4().hex[:12]}"
    source = Source(
        source_id=source_id,
        project_id=project.project_id,
        kind=kind,
        repo_ref=repo_ref,
        archive_hash=archive_hash,
        byte_size=byte_size,
        file_count=file_count,
        status="completed",
        inventory_json={"files": inventory},
        safety_report_json={"checks": safety_checks},
    )
    db.add(source)
    db.flush()

    analysis = analyze_files(inspected_files, preferred_order=list(inspected_files.keys()))
    run_id = f"run_{uuid.uuid4().hex[:12]}"
    run = AnalysisRun(
        run_id=run_id,
        project_id=project.project_id,
        source_id=source_id,
        analyzer_version=ANALYZER_VERSION,
        status="completed",
        summary_json={
            "filesInspected": analysis["filesInspected"],
            "inferredCapabilities": analysis["inferredCapabilities"],
            "redactionApplied": analysis["redactionApplied"],
            "codeExecuted": analysis["codeExecuted"],
        },
    )
    db.add(run)
    db.flush()

    for det in analysis["findings"]:
        comp_id = f"cmp_{uuid.uuid4().hex[:12]}"
        db.add(
            Component(
                component_id=comp_id,
                run_id=run_id,
                type=det.component_type,
                name=det.component_name,
            )
        )
        db.add(
            Finding(
                finding_id=f"fnd_{uuid.uuid4().hex[:12]}",
                component_id=comp_id,
                run_id=run_id,
                capability=det.capability,
                label=det.label,
                evidence_path=det.evidence_path,
                evidence_excerpt_sanitized=det.evidence_excerpt_sanitized,
                confidence=det.confidence,
                rule_id=det.rule_id,
                analyzer_version=ANALYZER_VERSION,
                user_status="needs_confirmation",
                warning=det.warning,
            )
        )

    project.status = "analyzed"
    db.flush()
    return source, run


def create_project_record(
    db: Session,
    settings: Settings,
    user_id: str,
    name: str,
    description: str,
    input_type: str,
    project_id: Optional[str] = None,
) -> Project:
    pid = project_id or f"prj_{uuid.uuid4().hex[:12]}"
    retention = datetime.now(timezone.utc) + timedelta(hours=settings.default_retention_hours)
    project = Project(
        project_id=pid,
        user_id=user_id,
        name=name,
        description=description,
        input_type=input_type,
        status="created",
        environment_tag="DEMO",
        retention_until=retention,
    )
    db.add(project)
    db.flush()

    # Seed initial unconfirmed requirement profile v1 so user can review & confirm cleanly
    create_profile_version(
        db,
        project,
        RequirementProfileUpsertRequest(
            workload=default_demo_workload(),
            weights=default_demo_weights(),
            sourcesMap=default_sources_map("sample" if input_type == "sample" else "manual"),
            notes="Initial draft profile created during project intake. Confirm before running recommendations.",
            confirm=False,
        ),
    )
    return project


def seed_sample_for_project(db: Session, project: Project) -> tuple[Source, AnalysisRun]:
    inventory = [
        {
            "path": path,
            "sizeBytes": len(content.encode("utf-8")),
            "status": "inspected",
            "reason": "Bundled offline sample repository file inspected statically",
        }
        for path, content in SAMPLE_REPO_FILES.items()
    ]
    safety_checks = [
        {
            "check": "offline_sample_fixture",
            "passed": True,
            "detail": "Loaded synthetic sample files without network access or GitHub tokens.",
        },
        {
            "check": "secret_redaction",
            "passed": True,
            "detail": "Synthetic credentials in connection.ts and .env.example are redacted before storage.",
        },
        {
            "check": "no_code_execution",
            "passed": True,
            "detail": "Static rules ran on plain text only; no scripts or builds executed.",
        },
    ]
    total_bytes = sum(len(c.encode("utf-8")) for c in SAMPLE_REPO_FILES.values())
    return record_source_and_analysis(
        db=db,
        project=project,
        kind="sample",
        inspected_files=SAMPLE_REPO_FILES,
        inventory=inventory,
        safety_checks=safety_checks,
        byte_size=total_bytes,
        file_count=len(SAMPLE_REPO_FILES),
        repo_ref="bundled-sample://sample-rest-api-platform",
    )


def load_or_reset_demo_project(
    db: Session, settings: Settings, user_id: str
) -> ProjectDetailResponse:
    """Create or reset a user-isolated seeded demo project (never shared globally)."""
    user_suffix = user_id.replace("usr_", "").replace("demo_", "")[-12:]
    demo_id = f"demo-{user_suffix}"
    existing = db.get(Project, demo_id)
    if existing is not None and existing.user_id == user_id:
        db.delete(existing)
        db.flush()
    elif existing is not None:
        demo_id = f"demo-{uuid.uuid4().hex[:12]}"

    project = create_project_record(
        db=db,
        settings=settings,
        user_id=user_id,
        name=DEMO_PROJECT_SEED["project"]["name"],
        description=DEMO_PROJECT_SEED["project"]["description"],
        input_type="sample",
        project_id=demo_id,
    )
    seed_sample_for_project(db, project)
    db.commit()
    return get_project_detail(db, project.project_id)


def get_project_summary(db: Session, project: Project) -> ProjectSummaryResponse:
    profiles = list(
        db.scalars(
            select(RequirementProfile)
            .where(RequirementProfile.project_id == project.project_id)
            .order_by(RequirementProfile.version.desc())
        ).all()
    )
    latest_prof = profiles[0] if profiles else None
    archs = list(
        db.scalars(select(Architecture).where(Architecture.project_id == project.project_id)).all()
    )
    feasible_count = sum(1 for a in archs if a.feasible)
    excluded_count = sum(1 for a in archs if not a.feasible)
    return ProjectSummaryResponse(
        projectId=project.project_id,
        name=project.name,
        description=project.description,
        inputType=project.input_type,
        status=project.status,
        environmentTag=project.environment_tag,
        retentionUntil=project.retention_until,
        createdAt=project.created_at,
        updatedAt=project.updated_at,
        latestProfileVersion=latest_prof.version if latest_prof else None,
        latestProfileConfirmed=latest_prof.is_confirmed if latest_prof else False,
        feasibleCandidateCount=feasible_count,
        excludedCandidateCount=excluded_count,
    )


def get_project_detail(db: Session, project_id: str) -> ProjectDetailResponse:
    project = db.get(Project, project_id)
    if project is None:
        raise AppError("PROJECT_NOT_FOUND", f"Project '{project_id}' was not found.", status_code=404)

    summary = get_project_summary(db, project)
    latest_source = db.scalars(
        select(Source)
        .where(Source.project_id == project_id)
        .order_by(Source.created_at.desc())
    ).first()
    latest_run = db.scalars(
        select(AnalysisRun)
        .where(AnalysisRun.project_id == project_id)
        .order_by(AnalysisRun.created_at.desc())
    ).first()
    profiles = list(
        db.scalars(
            select(RequirementProfile)
            .where(RequirementProfile.project_id == project_id)
            .order_by(RequirementProfile.version.desc())
        ).all()
    )
    archs = list(
        db.scalars(
            select(Architecture)
            .where(Architecture.project_id == project_id)
            .order_by(Architecture.feasible.desc(), Architecture.rank_position.asc())
        ).all()
    )

    return ProjectDetailResponse(
        **summary.model_dump(),
        latestSource=serialize_source(latest_source) if latest_source else None,
        latestAnalysisRun=serialize_analysis_run(db, latest_run, latest_source) if latest_run else None,
        profiles=[serialize_profile(p) for p in profiles],
        architectures=[serialize_architecture(db, a, include_graph=True) for a in archs],
    )


def serialize_artifact_with_report(db: Session, artifact: Artifact) -> ArtifactResponse:
    report = db.scalars(
        select(ValidationReport)
        .where(ValidationReport.artifact_id == artifact.artifact_id)
        .order_by(ValidationReport.created_at.desc())
    ).first()
    if report is None:
        raise AppError("VALIDATION_REPORT_NOT_FOUND", "Validation report missing for artifact.", status_code=404)
    cli_msg = next((n for n in (report.notes_json or []) if "Terraform CLI" in n or "Static template checks" in n), "Static template checks only — Terraform CLI validation not run.")
    return ArtifactResponse(
        artifactId=artifact.artifact_id,
        architectureId=artifact.architecture_id,
        projectId=artifact.project_id,
        kind=artifact.kind,
        patternId=artifact.pattern_id,
        supported=artifact.supported,
        unsupportedReasons=(
            [f"Pattern '{artifact.pattern_id}' is outside the curated Terraform subset v1."]
            if not artifact.supported
            else []
        ),
        files=artifact.files_json or {},
        checksum=artifact.checksum,
        validationReport=ValidationReportResponse(
            reportId=report.report_id,
            artifactId=artifact.artifact_id,
            result=report.result,
            cliExecuted=report.cli_executed,
            cliStatusMessage=cli_msg,
            toolVersion=report.tool_version,
            checks=[ValidationCheckItem(**c) for c in (report.checks_json or [])],
            notes=list(report.notes_json or []),
            createdAt=report.created_at,
        ),
        createdAt=artifact.created_at,
    )
