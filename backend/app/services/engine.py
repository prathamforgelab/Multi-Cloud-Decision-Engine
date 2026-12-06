"""Deterministic rule-based candidate generator, hard-constraint filter, cost estimator, and scorer."""

from dataclasses import dataclass
from typing import Any, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    ArchEdge,
    ArchNode,
    Architecture,
    Explanation,
    PriceRecord,
    Provider,
    Region,
    RequirementProfile,
    ScoreDimension,
    Service,
)
from app.db.seed import PRICE_DISCLAIMER, PRICING_EFFECTIVE_DATE
from app.schemas.domain import (
    ArchitectureCandidateResponse,
    CapabilityRole,
    CostLineItem,
    ExplanationResponse,
    ProviderCode,
    RecommendationSetResponse,
    ScoreDimensionResponse,
    ScoringWeights,
    WorkloadSpec,
)
from app.services.graph import build_architecture_graph
from app.services.requirements import serialize_profile

AVAILABILITY_FLOAT: dict[str, float] = {
    "99.0%": 99.0,
    "99.9%": 99.9,
    "99.95%": 99.95,
    "99.99%": 99.99,
}

DIMENSION_LABELS: dict[str, str] = {
    "cost": "Estimated Monthly Cost",
    "capabilityFit": "Capability Fit",
    "reliability": "Reliability / SLA Fixture",
    "securityAlignment": "Security Alignment",
    "regionalPerformanceFit": "Regional & Performance Fit",
    "operationalSimplicity": "Operational Simplicity",
}


@dataclass(frozen=True)
class CandidateBlueprint:
    key: str
    name: str
    providers: tuple[ProviderCode, ...]
    hybrid: bool
    pattern_id: Optional[str]
    role_map: dict[CapabilityRole, str]  # role -> service_id
    cross_cloud_supported: bool = True
    cross_cloud_identity_status: str = "supported"  # supported | unknown | unsupported


# Single-cloud candidates are always generated first, followed by pairwise hybrids (never >2 providers).
CANDIDATE_BLUEPRINTS: tuple[CandidateBlueprint, ...] = (
    CandidateBlueprint(
        key="gcp_single",
        name="GCP Single-Cloud Architecture",
        providers=("gcp",),
        hybrid=False,
        pattern_id="single-gcp-web-api",
        role_map={
            "networking-ingress": "gcp_net_clb",
            "compute": "gcp_compute_cloudrun",
            "relational-database": "gcp_db_cloudsql_postgres",
            "object-storage": "gcp_storage_gcs",
            "identity-access": "gcp_iam_secrets",
            "observability": "gcp_obs_monitoring",
        },
    ),
    CandidateBlueprint(
        key="aws_single",
        name="AWS Single-Cloud Architecture",
        providers=("aws",),
        hybrid=False,
        pattern_id="single-aws-web-api",
        role_map={
            "networking-ingress": "aws_net_apigw_alb",
            "compute": "aws_compute_apprunner",
            "relational-database": "aws_db_rds_postgres",
            "object-storage": "aws_storage_s3",
            "identity-access": "aws_iam_secrets",
            "observability": "aws_obs_cloudwatch",
        },
    ),
    CandidateBlueprint(
        key="azure_single",
        name="Azure Single-Cloud Architecture",
        providers=("azure",),
        hybrid=False,
        pattern_id="single-azure-web-api",
        role_map={
            "networking-ingress": "azure_net_appgw",
            "compute": "azure_compute_aca",
            "relational-database": "azure_db_postgres_flex",
            "object-storage": "azure_storage_blob",
            "identity-access": "azure_iam_keyvault",
            "observability": "azure_obs_monitor",
        },
    ),
    CandidateBlueprint(
        key="aws_gcp_hybrid",
        name="AWS + GCP Pairwise Hybrid",
        providers=("aws", "gcp"),
        hybrid=True,
        pattern_id="hybrid-aws-gcp-web-api",
        role_map={
            "networking-ingress": "gcp_net_clb",
            "compute": "gcp_compute_cloudrun",
            "relational-database": "aws_db_rds_postgres",
            "object-storage": "aws_storage_s3",
            "identity-access": "gcp_iam_secrets",
            "observability": "gcp_obs_monitoring",
        },
        cross_cloud_supported=True,
        cross_cloud_identity_status="supported",
    ),
    CandidateBlueprint(
        key="aws_azure_hybrid",
        name="AWS + Azure Pairwise Hybrid",
        providers=("aws", "azure"),
        hybrid=True,
        pattern_id=None,
        role_map={
            "networking-ingress": "aws_net_apigw_alb",
            "compute": "aws_compute_apprunner",
            "relational-database": "azure_db_postgres_flex",
            "object-storage": "azure_storage_blob",
            "identity-access": "aws_iam_secrets",
            "observability": "aws_obs_cloudwatch",
        },
        cross_cloud_supported=True,
        # Marked unknown in curated catalogue v1: unknown values must NOT silently pass mandatory security checks.
        cross_cloud_identity_status="unknown",
    ),
    CandidateBlueprint(
        key="azure_gcp_hybrid",
        name="Azure + GCP Pairwise Hybrid",
        providers=("azure", "gcp"),
        hybrid=True,
        pattern_id=None,
        role_map={
            "networking-ingress": "azure_net_appgw",
            "compute": "azure_compute_aca",
            "relational-database": "gcp_db_cloudsql_postgres",
            "object-storage": "gcp_storage_gcs",
            "identity-access": "azure_iam_keyvault",
            "observability": "azure_obs_monitor",
        },
        cross_cloud_supported=False,
        cross_cloud_identity_status="unsupported",
    ),
)


def _select_region_for_provider(
    provider_code: ProviderCode,
    preferred_country: str,
    regions_by_provider: dict[str, list[Region]],
) -> Optional[Region]:
    candidates = regions_by_provider.get(provider_code, [])
    if preferred_country == "ANY":
        return candidates[0] if candidates else None
    for reg in candidates:
        if reg.geography == preferred_country:
            return reg
    return None


def _evaluate_price_record(pr: PriceRecord, workload: WorkloadSpec) -> tuple[float, str]:
    """Compute synthetic monthly INR cost and quantity assumption from a fixture PriceRecord."""
    tier_meta = {}
    for part in (pr.tier or "").split("|"):
        if "=" in part:
            k, v = part.split("=", 1)
            tier_meta[k] = float(v)
    base = tier_meta.get("base", 0.0)
    rate = tier_meta.get("rate", pr.unit_price or 0.0)

    formula = pr.quantity_formula
    if "rps*" in formula:
        total = base + workload.peakRequestsPerSecond * rate
        qty = f"50% duty baseline + {workload.peakRequestsPerSecond} req/s peak"
    elif "storage*" in formula:
        total = base + workload.storageGB * rate
        qty = f"{workload.storageGB} GB provisioned storage"
    elif "egress*" in formula:
        total = base + workload.monthlyEgressGB * rate
        qty = f"{workload.monthlyEgressGB} GB/month outbound internet egress"
    else:
        total = base if base > 0 else rate
        qty = "1 baseline deployment unit/month"

    return round(total, 2), qty


def _compute_cost_estimate(
    blueprint: CandidateBlueprint,
    role_assignments: dict[CapabilityRole, dict[str, Any]],
    workload: WorkloadSpec,
    prices_index: dict[tuple[str, str], PriceRecord],
) -> tuple[list[CostLineItem], float, float, float, str, list[str]]:
    """Estimate monthly INR cost from synthetic fixtures, explicitly flagging hybrid egress & missing meters."""
    line_items: list[CostLineItem] = []
    warnings: list[str] = []
    estimate_status = "complete"
    total_inr = 0.0

    for role, assign in role_assignments.items():
        svc_id = assign["serviceId"]
        reg_id = assign["regionId"]
        pr = prices_index.get((svc_id, reg_id))
        if pr is None or pr.unit_price is None:
            estimate_status = "incomplete"
            warnings.append(f"Price meter for {assign['serviceName']} ({assign['region']}) is not included / unknown.")
            line_items.append(
                CostLineItem(
                    meter=f"{role} fixture",
                    serviceName=assign["serviceName"],
                    provider=assign["provider"],
                    region=assign["region"],
                    unit="unknown",
                    quantityAssumption="Not modeled in fixture",
                    unitPriceINR=None,
                    monthlyINR=None,
                    status="unknown",
                    effectiveDate=PRICING_EFFECTIVE_DATE,
                    sourceUrl=None,
                    fixtureFlag=True,
                )
            )
            continue

        monthly_cost, qty_assumption = _evaluate_price_record(pr, workload)
        total_inr += monthly_cost
        line_items.append(
            CostLineItem(
                meter=pr.sku_meter,
                serviceName=assign["serviceName"],
                provider=assign["provider"],
                region=assign["region"],
                unit=pr.unit,
                quantityAssumption=qty_assumption,
                unitPriceINR=pr.unit_price,
                monthlyINR=monthly_cost,
                status="modeled",
                effectiveDate=pr.effective_date,
                sourceUrl=pr.source_url,
                fixtureFlag=pr.fixture_flag,
            )
        )

    if blueprint.hybrid:
        # Never silently omit cross-provider transfer in a hybrid estimate.
        cross_gb = max(20, int(round(workload.monthlyEgressGB * 0.4 + workload.storageGB * 0.4)))
        cross_rate = 7.5
        cross_cost = round(cross_gb * cross_rate, 2)
        total_inr += cross_cost
        line_items.append(
            CostLineItem(
                meter="Cross-provider API/DB transfer egress",
                serviceName="Cross-Cloud Egress Estimate",
                provider=blueprint.providers[1],
                region=f"{role_assignments['compute']['region']} ↔ {role_assignments['relational-database']['region']}",
                unit="INR/GB transfer",
                quantityAssumption=f"Assumed {cross_gb} GB/month inter-cloud API-to-DB/storage traffic",
                unitPriceINR=cross_rate,
                monthlyINR=cross_cost,
                status="modeled",
                effectiveDate=PRICING_EFFECTIVE_DATE,
                sourceUrl=None,
                fixtureFlag=True,
            )
        )
        # Flag secondary cross-cloud dual-observability / interconnect tunnel uncertainty honestly.
        estimate_status = "incomplete"
        line_items.append(
            CostLineItem(
                meter="Dedicated cross-cloud VPN / private interconnect",
                serviceName="Cross-Cloud Interconnect (Unmodeled)",
                provider=blueprint.providers[0],
                region="cross-cloud",
                unit="INR/month + tunnel-hours",
                quantityAssumption="Not included / unknown unless private interconnect is required",
                unitPriceINR=None,
                monthlyINR=None,
                status="unknown",
                effectiveDate=PRICING_EFFECTIVE_DATE,
                sourceUrl=None,
                fixtureFlag=True,
            )
        )
        warnings.append(
            "Estimate incomplete: dedicated cross-cloud VPN/interconnect meter is not included / unknown; "
            "only modeled public TLS cross-cloud egress is included."
        )

    total_inr = round(total_inr, 2)
    min_inr = round(total_inr * 0.92, 2)
    max_inr = round(total_inr * (1.22 if estimate_status == "incomplete" else 1.12), 2)
    return line_items, total_inr, min_inr, max_inr, estimate_status, warnings


def _evaluate_hard_constraints(
    blueprint: CandidateBlueprint,
    workload: WorkloadSpec,
    role_assignments: dict[CapabilityRole, dict[str, Any]],
    monthly_cost_inr: float,
) -> list[tuple[str, str]]:
    """Apply explicit hard feasibility predicates BEFORE weighted scoring.

    Unknown values must NOT silently pass a mandatory constraint.
    """
    failures: list[tuple[str, str]] = []

    # 1. Allowed providers
    disallowed = [p for p in blueprint.providers if p not in workload.allowedProviders]
    if disallowed:
        failures.append(
            (
                "PROVIDER_NOT_ALLOWED",
                f"Uses provider(s) {', '.join(p.upper() for p in disallowed)} excluded by Allowed Providers setting.",
            )
        )

    # 2. Max providers (hard cap 2)
    effective_cap = min(workload.maxProviders, 2)
    if len(blueprint.providers) > effective_cap:
        failures.append(
            (
                "MAX_PROVIDERS_EXCEEDED",
                f"Requires {len(blueprint.providers)} providers, exceeding maxProviders={effective_cap}.",
            )
        )

    # 3. Residency / region availability
    for role, assign in role_assignments.items():
        if assign.get("regionMissing"):
            failures.append(
                (
                    "RESIDENCY_UNSUPPORTED",
                    f"No region matching residency '{workload.preferredCountry}' found for {assign['provider'].upper()} ({role}).",
                )
            )
            break

    # 4. Mandatory capabilities
    for req_cap in workload.requiredCapabilities:
        if req_cap not in role_assignments:
            failures.append(
                (
                    "MANDATORY_CAPABILITY_ABSENT",
                    f"Required capability '{req_cap}' is not mapped in this candidate.",
                )
            )

    # 5. Cross-cloud integration & unknown security metadata
    if blueprint.hybrid and not blueprint.cross_cloud_supported:
        failures.append(
            (
                "CROSS_CLOUD_INTEGRATION_UNSUPPORTED",
                (
                    f"No verified cross-cloud networking/database pairing exists for "
                    f"{' + '.join(p.upper() for p in blueprint.providers)} in curated catalogue v1."
                ),
            )
        )

    if "managed-identity-or-secrets" in workload.security:
        if blueprint.cross_cloud_identity_status == "unknown":
            failures.append(
                (
                    "UNKNOWN_REQUIRES_REVIEW",
                    (
                        "Cross-cloud managed identity / secret federation between "
                        f"{' and '.join(p.upper() for p in blueprint.providers)} is marked 'unknown' in curated catalogue v1. "
                        "Unknown data cannot silently pass a mandatory security requirement."
                    ),
                )
            )
        elif blueprint.cross_cloud_identity_status == "unsupported":
            failures.append(
                (
                    "SECURITY_UNSUPPORTED",
                    "Cross-cloud managed identity federation is unsupported for this pairing in curated catalogue v1.",
                )
            )

    # 6. Hard availability requirement
    target_sla = AVAILABILITY_FLOAT.get(workload.availabilityPreference, 99.9)
    min_component_sla = min(
        (float(a["slaPct"]) for a in role_assignments.values() if a.get("slaPct") is not None),
        default=0.0,
    )
    if workload.availabilityMode == "hard_requirement" and min_component_sla < target_sla:
        failures.append(
            (
                "AVAILABILITY_UNSUPPORTED",
                (
                    f"Minimum fixture service SLA ({min_component_sla:.2f}%) is below hard requirement "
                    f"{workload.availabilityPreference}. Single-region demo fixtures do not evidence multi-region active-active HA."
                ),
            )
        )

    # 7. Hard budget ceiling (when enabled)
    if workload.budgetIsHardConstraint and monthly_cost_inr > workload.monthlyBudgetINR:
        failures.append(
            (
                "BUDGET_EXCEEDED",
                (
                    f"Illustrative monthly cost ₹{monthly_cost_inr:,.0f} exceeds hard budget ceiling "
                    f"₹{workload.monthlyBudgetINR:,.0f}/month."
                ),
            )
        )

    return failures


def _score_candidate(
    blueprint: CandidateBlueprint,
    workload: WorkloadSpec,
    weights: ScoringWeights,
    role_assignments: dict[CapabilityRole, dict[str, Any]],
    monthly_cost_inr: float,
    estimate_status: str,
    cost_normalization_cap: float,
) -> tuple[float, list[ScoreDimensionResponse]]:
    """Compute reproducible weighted scores across all six dimensions.

    Invariant:
        total_score == round(sum(d.weightedContribution for d in dimensions), 2)
        d.weightedContribution == round(d.normalizedScore * d.normalizedWeight, 2)
    """
    norm_w = weights.normalized_map()

    # 1. Cost (lower cost -> higher normalized score, bounded against zero-denominator cap)
    safe_cap = max(cost_normalization_cap, 1.0)
    cost_norm = max(0.0, min(100.0, 100.0 * (1.0 - (monthly_cost_inr / safe_cap))))
    if estimate_status == "incomplete":
        cost_norm = max(0.0, cost_norm - 8.0)
    cost_norm = round(cost_norm, 2)

    # 2. Capability Fit (mean of service capability_fit_score for required capabilities)
    cap_scores = [
        float(a["attributes"].get("capability_fit_score", 85.0))
        for role, a in role_assignments.items()
        if role in workload.requiredCapabilities or not workload.requiredCapabilities
    ]
    cap_norm = round(sum(cap_scores) / max(len(cap_scores), 1), 2)

    # 3. Reliability (derived from lowest evidenced component SLA; hybrids face cross-boundary link penalty)
    slas = [float(a["slaPct"]) for a in role_assignments.values() if a.get("slaPct") is not None]
    min_sla = min(slas) if slas else 99.0
    if min_sla >= 99.99:
        rel_base = 96.0
    elif min_sla >= 99.95:
        rel_base = 90.0
    elif min_sla >= 99.9:
        rel_base = 82.0
    else:
        rel_base = 70.0
    if blueprint.hybrid:
        rel_base -= 8.0  # Cross-provider dependency chain lowers composite reliability margin
    rel_norm = round(max(0.0, min(100.0, rel_base)), 2)

    # 4. Security Alignment
    sec_scores = [float(a["attributes"].get("security_score", 86.0)) for a in role_assignments.values()]
    sec_base = sum(sec_scores) / max(len(sec_scores), 1)
    if blueprint.hybrid:
        sec_base -= 4.0  # Cross-cloud identity trust boundary requires additional governance
    sec_norm = round(max(0.0, min(100.0, sec_base)), 2)

    # 5. Regional & Performance Fit
    perf_key = "regional_perf_us_score" if workload.preferredCountry == "US" else "regional_perf_in_score"
    perf_scores = [float(a["attributes"].get(perf_key, 85.0)) for a in role_assignments.values()]
    perf_base = sum(perf_scores) / max(len(perf_scores), 1)
    if blueprint.hybrid:
        perf_base -= 6.0  # Cross-cloud hop latency penalty
    perf_norm = round(max(0.0, min(100.0, perf_base)), 2)

    # 6. Operational Simplicity
    ops_scores = [float(a["attributes"].get("ops_simplicity_score", 84.0)) for a in role_assignments.values()]
    ops_base = sum(ops_scores) / max(len(ops_scores), 1)
    if blueprint.hybrid:
        ops_base -= 22.0  # Dual consoles, billing, IAM, and cross-cloud observability burden
    ops_norm = round(max(0.0, min(100.0, ops_base)), 2)

    raw_weight_map = weights.model_dump()
    dimension_specs = [
        (
            "cost",
            f"₹{monthly_cost_inr:,.0f}",
            "INR/month (fixture)",
            cost_norm,
            (
                f"Bounded cost normalization against ceiling ₹{safe_cap:,.0f}/mo"
                + (" (includes -8.0 pt penalty for incomplete meter)." if estimate_status == "incomplete" else ".")
            ),
        ),
        (
            "capabilityFit",
            f"{cap_norm:.1f}",
            "avg capability fit / 100",
            cap_norm,
            f"Mean curated capability alignment across {len(cap_scores)} matched workload roles.",
        ),
        (
            "reliability",
            f"{min_sla:.2f}%",
            "min service SLA fixture",
            rel_norm,
            (
                f"Anchored on weakest link fixture SLA ({min_sla:.2f}%)"
                + (" minus 8.0 pt cross-cloud chain penalty." if blueprint.hybrid else "; provider SLA is not end-to-end availability.")
            ),
        ),
        (
            "securityAlignment",
            f"{len(workload.security)} controls",
            "verified controls",
            sec_norm,
            (
                "Encryption at rest/in transit and managed secret controls verified in curated catalogue"
                + (" (-4.0 pt cross-cloud IAM review overhead)." if blueprint.hybrid else ".")
            ),
        ),
        (
            "regionalPerformanceFit",
            workload.preferredCountry,
            "target geography",
            perf_norm,
            (
                f"Regional proximity score for {workload.preferredCountry}"
                + (" (-6.0 pt cross-provider network hop penalty)." if blueprint.hybrid else ".")
            ),
        ),
        (
            "operationalSimplicity",
            f"{len(blueprint.providers)} provider(s)",
            "operational boundary",
            ops_norm,
            (
                "Single-cloud unified IAM, billing, and telemetry."
                if not blueprint.hybrid
                else "Two-provider setup adds -22.0 pt penalty for dual IAM, cross-cloud egress tracking, and split telemetry."
            ),
        ),
    ]

    dimensions: list[ScoreDimensionResponse] = []
    total_score = 0.0
    for dim_key, raw_val, unit, norm_score, reason in dimension_specs:
        nw = norm_w[dim_key]
        contrib = round(norm_score * nw, 2)
        total_score += contrib
        dimensions.append(
            ScoreDimensionResponse(
                dimension=dim_key,
                label=DIMENSION_LABELS[dim_key],
                rawWeight=float(raw_weight_map[dim_key]),
                normalizedWeight=round(nw, 4),
                rawValue=raw_val,
                unit=unit,
                normalizedScore=norm_score,
                weightedContribution=contrib,
                reasonText=reason,
            )
        )

    return round(total_score, 2), dimensions


def generate_recommendations(
    db: Session,
    project_id: str,
    profile: RequirementProfile,
    weights_override: Optional[ScoringWeights] = None,
    previous_top_name: Optional[str] = None,
) -> RecommendationSetResponse:
    """Run deterministic candidate generation, hard constraint filtering, scoring, and graph serialization."""
    profile_dto = serialize_profile(profile)
    workload = profile_dto.workload
    weights = weights_override or profile_dto.weights

    # Remove prior recommendation records for this project so re-runs stay clean and deterministic
    existing_archs = list(
        db.scalars(select(Architecture).where(Architecture.project_id == project_id)).all()
    )
    for arch in existing_archs:
        db.delete(arch)
    db.flush()

    providers = {p.code: p for p in db.scalars(select(Provider)).all()}
    regions = list(db.scalars(select(Region)).all())
    regions_by_provider: dict[str, list[Region]] = {}
    for reg in regions:
        prov_code = next((p.code for p in providers.values() if p.provider_id == reg.provider_id), None)
        if prov_code:
            regions_by_provider.setdefault(prov_code, []).append(reg)

    services_by_id = {s.service_id: s for s in db.scalars(select(Service)).all()}
    prices_index = {(pr.service_id, pr.region_id): pr for pr in db.scalars(select(PriceRecord)).all()}

    preliminary: list[dict[str, Any]] = []
    for blueprint in CANDIDATE_BLUEPRINTS:
        role_assignments: dict[CapabilityRole, dict[str, Any]] = {}
        for role, svc_id in blueprint.role_map.items():
            svc = services_by_id.get(svc_id)
            if svc is None:
                continue
            prov_code = next(p.code for p in providers.values() if p.provider_id == svc.provider_id)
            region = _select_region_for_provider(prov_code, workload.preferredCountry, regions_by_provider)
            attrs = svc.attributes_json or {}
            role_assignments[role] = {
                "provider": prov_code,
                "serviceId": svc.service_id,
                "serviceName": svc.name,
                "regionId": region.region_id if region else "unknown",
                "region": region.code if region else f"unsupported-{workload.preferredCountry}",
                "regionMissing": region is None,
                "slaPct": attrs.get("sla_pct"),
                "encryptionAtRest": attrs.get("encryption_at_rest"),
                "encryptionInTransit": attrs.get("encryption_in_transit"),
                "limitations": svc.limitations_json or [],
                "summary": attrs.get("summary", ""),
                "attributes": attrs,
                "required": role in workload.requiredCapabilities,
            }

        line_items, monthly_cost, min_cost, max_cost, est_status, cost_warnings = _compute_cost_estimate(
            blueprint, role_assignments, workload, prices_index
        )
        hard_failures = _evaluate_hard_constraints(
            blueprint, workload, role_assignments, monthly_cost
        )
        preliminary.append(
            {
                "blueprint": blueprint,
                "role_assignments": role_assignments,
                "line_items": line_items,
                "monthly_cost": monthly_cost,
                "min_cost": min_cost,
                "max_cost": max_cost,
                "estimate_status": est_status,
                "cost_warnings": cost_warnings,
                "hard_failures": hard_failures,
            }
        )

    feasible_items = [item for item in preliminary if not item["hard_failures"]]
    max_feasible_cost = max((item["monthly_cost"] for item in feasible_items), default=float(workload.monthlyBudgetINR))
    cost_cap = max(float(workload.monthlyBudgetINR) * 1.5, max_feasible_cost * 1.15, 1.0)

    feasible_scored: list[dict[str, Any]] = []
    excluded_items: list[dict[str, Any]] = []

    for item in preliminary:
        blueprint: CandidateBlueprint = item["blueprint"]
        if item["hard_failures"]:
            excluded_items.append(item)
            continue
        total_score, dimensions = _score_candidate(
            blueprint=blueprint,
            workload=workload,
            weights=weights,
            role_assignments=item["role_assignments"],
            monthly_cost_inr=item["monthly_cost"],
            estimate_status=item["estimate_status"],
            cost_normalization_cap=cost_cap,
        )
        item["total_score"] = total_score
        item["dimensions"] = dimensions
        feasible_scored.append(item)

    # Sort descending by total score, tie-breaking deterministically: single-cloud first, then lower cost, then name
    feasible_scored.sort(
        key=lambda x: (-x["total_score"], 1 if x["blueprint"].hybrid else 0, x["monthly_cost"], x["blueprint"].name)
    )

    # Apply multi-cloud principle: prefer hybrid only when its margin exceeds configurable threshold
    hybrid_margin_note: Optional[str] = None
    if feasible_scored and feasible_scored[0]["blueprint"].hybrid:
        best_single_idx = next((i for i, it in enumerate(feasible_scored) if not it["blueprint"].hybrid), None)
        if best_single_idx is not None:
            margin = round(feasible_scored[0]["total_score"] - feasible_scored[best_single_idx]["total_score"], 2)
            if margin < workload.hybridMarginThreshold:
                promoted_single = feasible_scored.pop(best_single_idx)
                feasible_scored.insert(0, promoted_single)
                hybrid_margin_note = (
                    f"Single-cloud candidate retained #1 rank because hybrid lead ({margin:.2f} pts) "
                    f"is below configured hybrid margin threshold ({workload.hybridMarginThreshold:.1f} pts)."
                )

    feasible_responses: list[ArchitectureCandidateResponse] = []
    excluded_responses: list[ArchitectureCandidateResponse] = []

    best_score = feasible_scored[0]["total_score"] if feasible_scored else 0.0

    for rank_idx, item in enumerate(feasible_scored, start=1):
        blueprint = item["blueprint"]
        arch_id = f"arch_{blueprint.key}_{uuid.uuid4().hex[:8]}"
        graph = build_architecture_graph(
            architecture_id=arch_id,
            architecture_name=blueprint.name,
            providers=list(blueprint.providers),
            hybrid=blueprint.hybrid,
            role_assignments=item["role_assignments"],
        )

        assumptions = [
            f"Peak workload: {workload.peakRequestsPerSecond} req/s, Storage: {workload.storageGB} GB, Egress: {workload.monthlyEgressGB} GB/month.",
            f"Target geography: {workload.preferredCountry} ({workload.preferredRegionLabel}).",
            "Pricing computed from synthetic INR demo fixtures (effective 2026-01-15); not a provider quote.",
            "Provider service SLAs are component fixtures, not end-to-end application availability guarantees.",
        ]
        warnings = list(item["cost_warnings"])
        if blueprint.hybrid:
            warnings.append(
                "Hybrid architecture adds cross-provider egress, dual IAM policies, and operational overhead."
            )
        if blueprint.pattern_id is None:
            warnings.append("This candidate pattern is outside the curated Terraform template subset v1.")

        gap_to_top = round(best_score - item["total_score"], 2)
        top_dim = max(item["dimensions"], key=lambda d: d.weightedContribution)
        weakest_dim = min(item["dimensions"], key=lambda d: d.normalizedScore)

        explanations = [
            ExplanationResponse(
                kind="ranking",
                reasonCode="WEIGHTED_CRITERIA_SUMMARY",
                explanation=(
                    f"Ranked #{rank_idx} with score {item['total_score']:.2f}/100 under current weights. "
                    f"Strongest weighted contributor: {top_dim.label} ({top_dim.weightedContribution:.2f} pts); "
                    f"lowest normalized dimension: {weakest_dim.label} ({weakest_dim.normalizedScore:.1f}/100)."
                ),
            ),
            ExplanationResponse(
                kind="sensitivity",
                reasonCode="WHAT_COULD_CHANGE_RESULT",
                explanation=(
                    (
                        "Increasing weight on Cost or Operational Simplicity widens single-cloud advantage; "
                        "raising Reliability/Capability weights or setting hybridMarginThreshold=0 can shift hybrid placement."
                    )
                    if rank_idx == 1
                    else f"Trails #1 by {gap_to_top:.2f} pts; increasing weight on {top_dim.label} or lowering cost differences could alter its rank."
                ),
            ),
        ]
        if hybrid_margin_note and (rank_idx == 1 or blueprint.hybrid):
            explanations.append(
                ExplanationResponse(
                    kind="tradeoff",
                    reasonCode="HYBRID_MARGIN_THRESHOLD",
                    explanation=hybrid_margin_note,
                )
            )

        sensitivity_notes = [
            "Ranking is conditional on the selected inputs and weights.",
            f"Current Cost weight: {weights.cost:.0f}%, Capability Fit: {weights.capabilityFit:.0f}%, Operational Simplicity: {weights.operationalSimplicity:.0f}%.",
        ]

        arch_row = Architecture(
            architecture_id=arch_id,
            project_id=project_id,
            profile_id=profile.profile_id,
            profile_version=profile.version,
            name=blueprint.name,
            providers_json=list(blueprint.providers),
            hybrid=blueprint.hybrid,
            feasible=True,
            total_score=item["total_score"],
            rank_position=rank_idx,
            estimate_status=item["estimate_status"],
            monthly_cost_inr=item["monthly_cost"],
            monthly_cost_min_inr=item["min_cost"],
            monthly_cost_max_inr=item["max_cost"],
            cost_breakdown_json=[li.model_dump() for li in item["line_items"]],
            warnings_json=warnings,
            assumptions_json=assumptions,
            sensitivity_notes_json=sensitivity_notes,
            pattern_id=blueprint.pattern_id,
        )
        db.add(arch_row)

        for node in graph.nodes:
            db.add(
                ArchNode(
                    node_id=f"{arch_id}_{node.id}",
                    architecture_id=arch_id,
                    stable_id=node.id,
                    role=node.role,
                    provider=node.provider,
                    service_id=node.serviceId,
                    service_name=node.serviceName,
                    region=node.region,
                    label=node.label,
                    position_x=node.position.x,
                    position_y=node.position.y,
                    position_z=node.position.z,
                    attributes_json=node.attributes,
                )
            )
        for edge in graph.edges:
            db.add(
                ArchEdge(
                    edge_id=f"{arch_id}_{edge.id}",
                    architecture_id=arch_id,
                    stable_id=edge.id,
                    source_node_id=edge.source,
                    target_node_id=edge.target,
                    label=edge.label,
                    relationship_type=edge.relationship,
                    protocol=edge.protocol,
                    data_class=edge.dataClass,
                    crosses_boundary=edge.crossesProviderBoundary,
                    egress_note=edge.egressNote,
                )
            )
        for dim in item["dimensions"]:
            db.add(
                ScoreDimension(
                    score_id=f"sc_{uuid.uuid4().hex[:12]}",
                    architecture_id=arch_id,
                    dimension=dim.dimension,
                    weight=dim.rawWeight,
                    raw_value=dim.rawValue,
                    unit=dim.unit,
                    normalized_score=dim.normalizedScore,
                    weighted_contribution=dim.weightedContribution,
                    reason_text=dim.reasonText,
                )
            )
        for exp in explanations:
            db.add(
                Explanation(
                    explanation_id=f"exp_{uuid.uuid4().hex[:12]}",
                    architecture_id=arch_id,
                    kind=exp.kind,
                    reason_code=exp.reasonCode,
                    explanation=exp.explanation,
                )
            )

        feasible_responses.append(
            ArchitectureCandidateResponse(
                architectureId=arch_id,
                projectId=project_id,
                profileId=profile.profile_id,
                profileVersion=profile.version,
                name=blueprint.name,
                providers=list(blueprint.providers),
                hybrid=blueprint.hybrid,
                feasible=True,
                totalScore=item["total_score"],
                rankPosition=rank_idx,
                estimateStatus=item["estimate_status"],
                monthlyCostINR=item["monthly_cost"],
                monthlyCostMinINR=item["min_cost"],
                monthlyCostMaxINR=item["max_cost"],
                costDisclaimer=PRICE_DISCLAIMER,
                costBreakdown=item["line_items"],
                scoreDimensions=item["dimensions"],
                explanations=explanations,
                warnings=warnings,
                assumptions=assumptions,
                sensitivityNotes=sensitivity_notes,
                patternId=blueprint.pattern_id,
                graph=graph,
            )
        )

    for item in excluded_items:
        blueprint = item["blueprint"]
        arch_id = f"arch_excl_{blueprint.key}_{uuid.uuid4().hex[:8]}"
        explanations = [
            ExplanationResponse(kind="exclusion", reasonCode=code, explanation=msg)
            for code, msg in item["hard_failures"]
        ]
        arch_row = Architecture(
            architecture_id=arch_id,
            project_id=project_id,
            profile_id=profile.profile_id,
            profile_version=profile.version,
            name=blueprint.name,
            providers_json=list(blueprint.providers),
            hybrid=blueprint.hybrid,
            feasible=False,
            total_score=None,
            rank_position=None,
            estimate_status=item["estimate_status"],
            monthly_cost_inr=item["monthly_cost"],
            monthly_cost_min_inr=item["min_cost"],
            monthly_cost_max_inr=item["max_cost"],
            cost_breakdown_json=[li.model_dump() for li in item["line_items"]],
            warnings_json=item["cost_warnings"],
            assumptions_json=["Excluded by hard feasibility constraints before weighted scoring."],
            sensitivity_notes_json=[],
            pattern_id=blueprint.pattern_id,
        )
        db.add(arch_row)
        for exp in explanations:
            db.add(
                Explanation(
                    explanation_id=f"exp_{uuid.uuid4().hex[:12]}",
                    architecture_id=arch_id,
                    kind=exp.kind,
                    reason_code=exp.reasonCode,
                    explanation=exp.explanation,
                )
            )
        excluded_responses.append(
            ArchitectureCandidateResponse(
                architectureId=arch_id,
                projectId=project_id,
                profileId=profile.profile_id,
                profileVersion=profile.version,
                name=blueprint.name,
                providers=list(blueprint.providers),
                hybrid=blueprint.hybrid,
                feasible=False,
                totalScore=None,
                rankPosition=None,
                estimateStatus=item["estimate_status"],
                monthlyCostINR=item["monthly_cost"],
                monthlyCostMinINR=item["min_cost"],
                monthlyCostMaxINR=item["max_cost"],
                costDisclaimer=PRICE_DISCLAIMER,
                costBreakdown=item["line_items"],
                scoreDimensions=[],
                explanations=explanations,
                warnings=item["cost_warnings"],
                assumptions=["Excluded by hard feasibility constraints before weighted scoring."],
                sensitivityNotes=[],
                patternId=blueprint.pattern_id,
                graph=None,
            )
        )

    db.flush()

    best_candidate = feasible_responses[0] if feasible_responses else None
    ranking_changed: Optional[bool] = None
    if previous_top_name and best_candidate:
        ranking_changed = previous_top_name != best_candidate.name

    summary = (
        f"{best_candidate.name} ranked #1 ({best_candidate.totalScore:.2f}/100) out of "
        f"{len(feasible_responses)} feasible and {len(excluded_responses)} excluded candidates."
        if best_candidate
        else f"No feasible candidates satisfied all hard constraints ({len(excluded_responses)} excluded)."
    )

    return RecommendationSetResponse(
        projectId=project_id,
        profileId=profile.profile_id,
        profileVersion=profile.version,
        feasibleCount=len(feasible_responses),
        excludedCount=len(excluded_responses),
        bestCandidateId=best_candidate.architectureId if best_candidate else None,
        rankingChanged=ranking_changed,
        rankingSummary=summary,
        weightsUsed=weights,
        feasibleCandidates=feasible_responses,
        excludedCandidates=excluded_responses,
    )
