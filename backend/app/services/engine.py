"""Deterministic rule-based candidate generator, hard-constraint filter, cost estimator, and scorer."""

from dataclasses import dataclass
import math
from typing import Any, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.models import (
    ArchEdge,
    ArchNode,
    Architecture,
    Capability,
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

DIMENSION_ORDER: dict[str, int] = {
    "cost": 0,
    "capabilityFit": 1,
    "reliability": 2,
    "securityAlignment": 3,
    "regionalPerformanceFit": 4,
    "operationalSimplicity": 5,
}

# Synchronous/data-path roles whose availability directly governs end-to-end architecture availability.
CRITICAL_AVAILABILITY_ROLES: frozenset[str] = frozenset(
    {
        "networking-ingress",
        "compute",
        "relational-database",
        "object-storage",
        "identity-access",
    }
)

KNOWN_SECURITY_CONTROLS: dict[str, tuple[str, str, str]] = {
    "encryption-at-rest": (
        "encryptionAtRest",
        "ENCRYPTION_AT_REST_UNSUPPORTED",
        "encryption at rest",
    ),
    "encryption-in-transit": (
        "encryptionInTransit",
        "ENCRYPTION_IN_TRANSIT_UNSUPPORTED",
        "encryption in transit (TLS)",
    ),
    "managed-identity-or-secrets": (
        "managedIdentityOrSecrets",
        "SECURITY_UNSUPPORTED",
        "managed identity or secrets management",
    ),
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
    cross_cloud_transit_status: str = "supported"  # supported | unknown | unsupported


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
        cross_cloud_transit_status="supported",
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
        cross_cloud_transit_status="supported",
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
        cross_cloud_transit_status="unsupported",
    ),
)


def _safe_float(value: Any) -> Optional[float]:
    if isinstance(value, bool) or value is None:
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def _select_region_for_service(
    provider_code: ProviderCode,
    preferred_country: str,
    regions_by_provider: dict[str, list[Region]],
    supported_region_codes: Any,
) -> tuple[Optional[Region], Optional[str]]:
    """Resolve a region matching both residency preference and the service's supported region list."""
    if not isinstance(supported_region_codes, list) or not supported_region_codes:
        return None, f"Service lacks supported region metadata for {provider_code.upper()}."

    supported_set = {str(code).strip() for code in supported_region_codes if str(code).strip()}
    if not supported_set:
        return None, f"Service lacks supported region metadata for {provider_code.upper()}."

    candidates = regions_by_provider.get(provider_code, [])
    for reg in candidates:
        if preferred_country != "ANY" and reg.geography != preferred_country:
            continue
        if reg.code in supported_set:
            return reg, None

    return (
        None,
        f"No region matching residency '{preferred_country}' is supported by this {provider_code.upper()} service.",
    )


def _evaluate_price_record(pr: PriceRecord, workload: WorkloadSpec) -> tuple[float, str]:
    """Compute synthetic monthly INR cost and quantity assumption from a fixture PriceRecord."""
    tier_meta: dict[str, float] = {}
    for part in (pr.tier or "").split("|"):
        if "=" in part:
            k, v = part.split("=", 1)
            parsed = _safe_float(v)
            if parsed is not None:
                tier_meta[k] = parsed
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

    return round(max(0.0, total), 2), qty


def _compute_availability_metrics(
    blueprint: CandidateBlueprint,
    role_assignments: dict[CapabilityRole, dict[str, Any]],
) -> dict[str, Any]:
    """Distinguish component SLAs from composite architecture-level availability."""
    if not role_assignments:
        return {
            "sla_known": False,
            "missing_services": ["all candidate services"],
            "min_component_sla": None,
            "composite_arch_sla": None,
        }

    missing_services: list[str] = []
    all_slas: list[float] = []
    critical_slas: list[float] = []

    for role, assign in role_assignments.items():
        sla = _safe_float(assign.get("slaPct"))
        if sla is None or sla <= 0.0 or sla > 100.0:
            missing_services.append(f"{assign['serviceName']} ({role})")
            continue
        all_slas.append(sla)
        if role in CRITICAL_AVAILABILITY_ROLES:
            critical_slas.append(sla)

    if missing_services or not all_slas:
        return {
            "sla_known": False,
            "missing_services": missing_services or ["all services"],
            "min_component_sla": round(min(all_slas), 4) if all_slas else None,
            "composite_arch_sla": None,
        }

    min_component_sla = round(min(all_slas), 4)
    series_slas = critical_slas if critical_slas else all_slas
    composite_prob = 1.0
    for sla in series_slas:
        composite_prob *= sla / 100.0

    # Cross-cloud traffic introduces an inter-provider public internet / transit dependency.
    if blueprint.hybrid:
        composite_prob *= 0.999

    composite_arch_sla = round(composite_prob * 100.0, 4)
    return {
        "sla_known": True,
        "missing_services": [],
        "min_component_sla": min_component_sla,
        "composite_arch_sla": composite_arch_sla,
    }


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

    if not role_assignments:
        estimate_status = "incomplete"
        warnings.append("No services mapped in candidate; cost estimate is incomplete.")

    for role, assign in role_assignments.items():
        svc_id = assign["serviceId"]
        reg_id = assign["regionId"]
        pr = prices_index.get((svc_id, reg_id))
        unit_price = _safe_float(pr.unit_price) if pr is not None else None
        if pr is None or unit_price is None:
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
                unitPriceINR=unit_price,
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

        compute_region = role_assignments.get("compute", {}).get("region") or next(
            (a["region"] for a in role_assignments.values() if a["provider"] == blueprint.providers[0]),
            "unknown",
        )
        data_region = role_assignments.get("relational-database", {}).get("region") or next(
            (a["region"] for a in role_assignments.values() if a["provider"] == blueprint.providers[-1]),
            "unknown",
        )
        line_items.append(
            CostLineItem(
                meter="Cross-provider API/DB transfer egress",
                serviceName="Cross-Cloud Egress Estimate",
                provider=blueprint.providers[1] if len(blueprint.providers) > 1 else blueprint.providers[0],
                region=f"{compute_region} ↔ {data_region}",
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
    missing_or_invalid_roles: list[str],
    availability_metrics: dict[str, Any],
    monthly_cost_inr: float,
    estimate_status: str,
) -> list[tuple[str, str]]:
    """Apply explicit hard feasibility predicates BEFORE weighted scoring.

    Unknown or missing values must NEVER silently pass a mandatory constraint.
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

    # 3. Residency / per-service region availability
    region_errors: list[str] = []
    for role, assign in role_assignments.items():
        if assign.get("regionMissing"):
            region_errors.append(
                assign.get("regionReason")
                or f"No region matching residency '{workload.preferredCountry}' found for {assign['provider'].upper()} ({role})."
            )
    if region_errors:
        failures.append(("RESIDENCY_UNSUPPORTED", region_errors[0]))

    # 4. Mandatory capabilities & service-catalogue integrity
    if missing_or_invalid_roles:
        failures.append(
            (
                "MANDATORY_CAPABILITY_ABSENT",
                "Candidate service mapping invalid or missing for: " + ", ".join(missing_or_invalid_roles) + ".",
            )
        )
    for req_cap in workload.requiredCapabilities:
        if req_cap not in role_assignments:
            failures.append(
                (
                    "MANDATORY_CAPABILITY_ABSENT",
                    f"Required capability '{req_cap}' is not mapped in this candidate.",
                )
            )
        elif not role_assignments[req_cap].get("capabilityVerified", True):
            failures.append(
                (
                    "CAPABILITY_UNVERIFIED",
                    f"Required capability '{req_cap}' failed service-capability verification.",
                )
            )

    # 5. Cross-cloud integration & explicit mandatory security validation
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

    for sec_req in workload.security:
        if sec_req in KNOWN_SECURITY_CONTROLS:
            attr_key, unsupported_code, label = KNOWN_SECURITY_CONTROLS[sec_req]
            unsupported_svcs: list[str] = []
            unknown_svcs: list[str] = []
            for assign in role_assignments.values():
                val = assign.get(attr_key)
                if val is True:
                    continue
                if val is False:
                    unsupported_svcs.append(assign["serviceName"])
                else:
                    unknown_svcs.append(assign["serviceName"])

            if unsupported_svcs:
                failures.append(
                    (
                        unsupported_code,
                        f"Service(s) {', '.join(unsupported_svcs)} do not satisfy mandatory {label}.",
                    )
                )
            if unknown_svcs:
                failures.append(
                    (
                        "UNKNOWN_REQUIRES_REVIEW",
                        (
                            f"Mandatory {label} status is unknown/unverified for {', '.join(unknown_svcs)}. "
                            "Unknown security metadata cannot silently pass."
                        ),
                    )
                )

            if sec_req == "managed-identity-or-secrets" and blueprint.hybrid:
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

            if sec_req == "encryption-in-transit" and blueprint.hybrid:
                if blueprint.cross_cloud_transit_status == "unknown":
                    failures.append(
                        (
                            "UNKNOWN_REQUIRES_REVIEW",
                            "Cross-cloud transit encryption verification is unknown for this pairing.",
                        )
                    )
                elif blueprint.cross_cloud_transit_status == "unsupported":
                    failures.append(
                        (
                            "ENCRYPTION_IN_TRANSIT_UNSUPPORTED",
                            "Cross-cloud encryption in transit is unsupported for this pairing in curated catalogue v1.",
                        )
                    )
        else:
            # Unknown/custom security requirement: never silently pass unless explicitly verified True on all services.
            snake_key = sec_req.replace("-", "_")
            unknown_svcs = []
            unverified_svcs = []
            for assign in role_assignments.values():
                attrs = assign.get("attributes") or {}
                raw_val = attrs.get(sec_req, attrs.get(snake_key))
                if raw_val is True:
                    continue
                if raw_val == "unknown":
                    unknown_svcs.append(assign["serviceName"])
                else:
                    unverified_svcs.append(assign["serviceName"])
            if unknown_svcs:
                failures.append(
                    (
                        "UNKNOWN_REQUIRES_REVIEW",
                        f"Mandatory security capability '{sec_req}' is marked 'unknown' for {', '.join(unknown_svcs)}.",
                    )
                )
            elif unverified_svcs or not role_assignments:
                failures.append(
                    (
                        "SECURITY_CAPABILITY_UNSUPPORTED",
                        (
                            f"Mandatory security capability '{sec_req}' is unsupported or unverified in curated catalogue v1; "
                            "cannot silently pass."
                        ),
                    )
                )

    # 6. Hard availability requirement (distinguishing component SLA from composite architecture availability)
    if workload.availabilityMode == "hard_requirement":
        target_sla = AVAILABILITY_FLOAT.get(workload.availabilityPreference, 99.9)
        if not availability_metrics["sla_known"]:
            failures.append(
                (
                    "AVAILABILITY_UNKNOWN",
                    (
                        f"Missing or invalid SLA metadata for {', '.join(availability_metrics['missing_services'])}. "
                        f"Unknown SLA cannot satisfy hard availability requirement {workload.availabilityPreference}."
                    ),
                )
            )
        else:
            min_comp = availability_metrics["min_component_sla"]
            comp_arch = availability_metrics["composite_arch_sla"]
            if comp_arch < target_sla:
                if min_comp < target_sla:
                    msg = (
                        f"Minimum component SLA ({min_comp:.2f}%) and composite architecture availability "
                        f"(~{comp_arch:.2f}%) are below hard requirement {workload.availabilityPreference}. "
                        "Single-region demo fixtures do not evidence multi-region active-active HA."
                    )
                else:
                    msg = (
                        f"Estimated composite architecture availability (~{comp_arch:.2f}%) across serial components "
                        f"is below hard requirement {workload.availabilityPreference}, even though individual component SLAs "
                        f"are >= {min_comp:.2f}%. Component SLAs do not equal architecture-level availability without multi-AZ/multi-region HA."
                    )
                failures.append(("AVAILABILITY_UNSUPPORTED", msg))

    # 7. Hard budget ceiling (incomplete/unknown cost estimates cannot pass hard budget)
    if workload.budgetIsHardConstraint:
        if estimate_status != "complete":
            failures.append(
                (
                    "BUDGET_ESTIMATE_INCOMPLETE",
                    (
                        f"Estimate status is '{estimate_status}' due to unknown/unmodeled cost meters; "
                        f"cannot verify hard budget ceiling ₹{workload.monthlyBudgetINR:,.0f}/month."
                    ),
                )
            )
        if monthly_cost_inr > workload.monthlyBudgetINR:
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
    availability_metrics: dict[str, Any],
    monthly_cost_inr: float,
    estimate_status: str,
    cost_normalization_cap: float,
) -> tuple[float, list[ScoreDimensionResponse]]:
    """Compute reproducible weighted scores across all six dimensions.

    Invariant:
        total_score == round(sum(d.weightedContribution for d in dimensions), 2)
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
        _safe_float(a["attributes"].get("capability_fit_score"))
        for role, a in role_assignments.items()
        if role in workload.requiredCapabilities or not workload.requiredCapabilities
    ]
    valid_cap_scores = [s for s in cap_scores if s is not None]
    cap_norm = round(max(0.0, min(100.0, sum(valid_cap_scores) / max(len(valid_cap_scores), 1))), 2) if valid_cap_scores else 0.0

    # 3. Reliability (anchored on composite architecture availability, not component SLA alone)
    if not availability_metrics["sla_known"]:
        rel_norm = 0.0
        rel_raw_val = "unknown"
        rel_reason = (
            "Missing or unknown component SLA metadata in catalogue fixture; scored conservatively at 0.0."
        )
    else:
        comp_arch = availability_metrics["composite_arch_sla"]
        min_comp = availability_metrics["min_component_sla"]
        if comp_arch >= 99.95:
            rel_base = 96.0
        elif comp_arch >= 99.9:
            rel_base = 90.0
        elif comp_arch >= 99.75:
            rel_base = 84.0
        elif comp_arch >= 99.5:
            rel_base = 78.0
        elif comp_arch >= 99.0:
            rel_base = 70.0
        else:
            rel_base = 55.0
        if blueprint.hybrid:
            rel_base -= 6.0  # Additional operational failover coordination penalty across providers
        rel_norm = round(max(0.0, min(100.0, rel_base)), 2)
        rel_raw_val = f"~{comp_arch:.2f}% arch (min svc {min_comp:.2f}%)"
        rel_reason = (
            f"Estimated serial composite availability ~{comp_arch:.2f}% across critical components "
            f"(distinct from weakest component SLA {min_comp:.2f}%; single-region fixtures do not guarantee end-to-end HA)"
            + (" with -6.0 pt cross-cloud coordination penalty." if blueprint.hybrid else ".")
        )

    # 4. Security Alignment
    sec_scores = [_safe_float(a["attributes"].get("security_score")) for a in role_assignments.values()]
    valid_sec_scores = [s for s in sec_scores if s is not None]
    sec_base = (sum(valid_sec_scores) / len(valid_sec_scores)) if valid_sec_scores else 0.0
    if blueprint.hybrid and valid_sec_scores:
        sec_base -= 4.0  # Cross-cloud identity trust boundary requires additional governance
    sec_norm = round(max(0.0, min(100.0, sec_base)), 2)

    # 5. Regional & Performance Fit
    perf_key = "regional_perf_us_score" if workload.preferredCountry == "US" else "regional_perf_in_score"
    perf_scores = [_safe_float(a["attributes"].get(perf_key)) for a in role_assignments.values()]
    valid_perf_scores = [s for s in perf_scores if s is not None]
    perf_base = (sum(valid_perf_scores) / len(valid_perf_scores)) if valid_perf_scores else 0.0
    if blueprint.hybrid and valid_perf_scores:
        perf_base -= 6.0  # Cross-cloud hop latency penalty
    perf_norm = round(max(0.0, min(100.0, perf_base)), 2)

    # 6. Operational Simplicity
    ops_scores = [_safe_float(a["attributes"].get("ops_simplicity_score")) for a in role_assignments.values()]
    valid_ops_scores = [s for s in ops_scores if s is not None]
    ops_base = (sum(valid_ops_scores) / len(valid_ops_scores)) if valid_ops_scores else 0.0
    if blueprint.hybrid and valid_ops_scores:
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
            f"Mean curated capability alignment across {len(valid_cap_scores)} matched workload roles.",
        ),
        (
            "reliability",
            rel_raw_val,
            "composite vs component SLA",
            rel_norm,
            rel_reason,
        ),
        (
            "securityAlignment",
            f"{len(workload.security)} controls",
            "verified controls",
            sec_norm,
            (
                "Mandatory security controls verified against curated catalogue attributes"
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

    try:
        weights.normalized_map()
    except ValueError as exc:
        raise AppError("INVALID_WEIGHTS", str(exc), status_code=400) from exc

    # Remove prior recommendation records for this project so re-runs stay clean and deterministic
    existing_archs = list(
        db.scalars(select(Architecture).where(Architecture.project_id == project_id)).all()
    )
    for arch in existing_archs:
        db.delete(arch)
    db.flush()

    providers_list = list(db.scalars(select(Provider)).all())
    provider_by_id = {p.provider_id: p for p in providers_list}
    regions = list(db.scalars(select(Region).order_by(Region.region_id)).all())
    regions_by_provider: dict[str, list[Region]] = {}
    for reg in regions:
        prov = provider_by_id.get(reg.provider_id)
        if prov is not None:
            regions_by_provider.setdefault(prov.code, []).append(reg)

    services_by_id = {s.service_id: s for s in db.scalars(select(Service)).all()}
    capabilities_by_service = {c.service_id: c for c in db.scalars(select(Capability)).all()}
    prices_index = {(pr.service_id, pr.region_id): pr for pr in db.scalars(select(PriceRecord)).all()}

    preliminary: list[dict[str, Any]] = []
    for blueprint in CANDIDATE_BLUEPRINTS:
        role_assignments: dict[CapabilityRole, dict[str, Any]] = {}
        missing_or_invalid_roles: list[str] = []

        for role, svc_id in blueprint.role_map.items():
            svc = services_by_id.get(svc_id)
            if svc is None:
                missing_or_invalid_roles.append(f"{role} ({svc_id} missing)")
                continue
            if svc.role != role:
                missing_or_invalid_roles.append(f"{role} ({svc.name} role mismatch: {svc.role})")
                continue
            prov = provider_by_id.get(svc.provider_id)
            if prov is None:
                missing_or_invalid_roles.append(f"{role} (provider missing)")
                continue

            prov_code: ProviderCode = prov.code  # type: ignore[assignment]
            attrs = svc.attributes_json or {}
            cap_record = capabilities_by_service.get(svc.service_id)
            capability_verified = cap_record is None or cap_record.role == role

            region, region_err = _select_region_for_service(
                prov_code,
                workload.preferredCountry,
                regions_by_provider,
                attrs.get("regions"),
            )
            role_assignments[role] = {
                "provider": prov_code,
                "serviceId": svc.service_id,
                "serviceName": svc.name,
                "regionId": region.region_id if region else "unknown",
                "region": region.code if region else f"unsupported-{workload.preferredCountry}",
                "regionMissing": region is None,
                "regionReason": region_err,
                "slaPct": attrs.get("sla_pct"),
                "encryptionAtRest": attrs.get("encryption_at_rest"),
                "encryptionInTransit": attrs.get("encryption_in_transit"),
                "managedIdentityOrSecrets": attrs.get("managed_identity_or_secrets"),
                "capabilityVerified": capability_verified,
                "limitations": svc.limitations_json or [],
                "summary": attrs.get("summary", ""),
                "attributes": attrs,
                "required": role in workload.requiredCapabilities,
            }

        availability_metrics = _compute_availability_metrics(blueprint, role_assignments)
        line_items, monthly_cost, min_cost, max_cost, est_status, cost_warnings = _compute_cost_estimate(
            blueprint, role_assignments, workload, prices_index
        )
        hard_failures = _evaluate_hard_constraints(
            blueprint=blueprint,
            workload=workload,
            role_assignments=role_assignments,
            missing_or_invalid_roles=missing_or_invalid_roles,
            availability_metrics=availability_metrics,
            monthly_cost_inr=monthly_cost,
            estimate_status=est_status,
        )
        preliminary.append(
            {
                "blueprint": blueprint,
                "role_assignments": role_assignments,
                "availability_metrics": availability_metrics,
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
            availability_metrics=item["availability_metrics"],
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

    # Apply multi-cloud principle: prefer hybrid only when its margin over best single-cloud exceeds threshold.
    hybrid_margin_applied = False
    raw_top_item = feasible_scored[0] if feasible_scored else None
    displaced_hybrid_keys: set[str] = set()
    if feasible_scored and feasible_scored[0]["blueprint"].hybrid:
        best_single_idx = next((i for i, it in enumerate(feasible_scored) if not it["blueprint"].hybrid), None)
        if best_single_idx is not None:
            margin = round(feasible_scored[0]["total_score"] - feasible_scored[best_single_idx]["total_score"], 2)
            if margin < workload.hybridMarginThreshold:
                hybrid_margin_applied = True
                displaced_hybrid_keys = {
                    feasible_scored[i]["blueprint"].key for i in range(best_single_idx)
                }
                promoted_single = feasible_scored.pop(best_single_idx)
                feasible_scored.insert(0, promoted_single)

    feasible_responses: list[ArchitectureCandidateResponse] = []
    excluded_responses: list[ArchitectureCandidateResponse] = []

    rank1_item = feasible_scored[0] if feasible_scored else None
    rank1_score = rank1_item["total_score"] if rank1_item else 0.0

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

        avail_meta = item["availability_metrics"]
        avail_assumption = (
            f"Provider component SLAs (min {avail_meta['min_component_sla']:.2f}%) are distinct from "
            f"estimated serial architecture availability (~{avail_meta['composite_arch_sla']:.2f}%); "
            "single-region fixtures do not prove end-to-end HA."
            if avail_meta["sla_known"]
            else "Missing service SLA metadata disclosed conservatively; single-region fixtures do not prove end-to-end HA."
        )
        assumptions = [
            f"Peak workload: {workload.peakRequestsPerSecond} req/s, Storage: {workload.storageGB} GB, Egress: {workload.monthlyEgressGB} GB/month.",
            f"Target geography: {workload.preferredCountry} ({workload.preferredRegionLabel}).",
            "Pricing computed from synthetic INR demo fixtures (effective 2026-01-15); not a provider quote.",
            avail_assumption,
        ]
        warnings = list(item["cost_warnings"])
        if blueprint.hybrid:
            warnings.append(
                "Hybrid architecture adds cross-provider egress, dual IAM policies, and operational overhead."
            )
        if blueprint.pattern_id is None:
            warnings.append("This candidate pattern is outside the curated Terraform template subset v1.")

        top_dim = max(item["dimensions"], key=lambda d: d.weightedContribution)
        weakest_dim = min(item["dimensions"], key=lambda d: d.normalizedScore)
        is_displaced_hybrid = blueprint.key in displaced_hybrid_keys

        if rank_idx == 1 and hybrid_margin_applied and raw_top_item is not None:
            lead_deficit = round(raw_top_item["total_score"] - item["total_score"], 2)
            ranking_text = (
                f"Ranked #1 (score {item['total_score']:.2f}/100) under the hybrid-margin policy: although "
                f"{raw_top_item['blueprint'].name} scored {raw_top_item['total_score']:.2f}/100 (+{lead_deficit:.2f} pts), "
                f"its lead is below the configured hybrid margin threshold ({workload.hybridMarginThreshold:.1f} pts). "
                f"Strongest weighted contributor: {top_dim.label} ({top_dim.weightedContribution:.2f} pts); "
                f"lowest normalized dimension: {weakest_dim.label} ({weakest_dim.normalizedScore:.1f}/100)."
            )
            sensitivity_text = (
                f"Lowering hybridMarginThreshold to {lead_deficit:.2f} pts or below, or adjusting weights so "
                f"{raw_top_item['blueprint'].name} leads by at least {workload.hybridMarginThreshold:.1f} pts, "
                "would promote the hybrid candidate to #1."
            )
            tradeoff_text = (
                f"Single-cloud candidate retained #1 rank because top hybrid lead ({lead_deficit:.2f} pts) "
                f"is below configured hybrid margin threshold ({workload.hybridMarginThreshold:.1f} pts)."
            )
        elif is_displaced_hybrid and rank1_item is not None:
            raw_lead = round(item["total_score"] - rank1_score, 2)
            ranking_text = (
                f"Ranked #{rank_idx} despite scoring {item['total_score']:.2f}/100 "
                f"(+{raw_lead:.2f} pts above #1 {rank1_item['blueprint'].name}) because its hybrid lead "
                f"is below the configured hybrid margin threshold ({workload.hybridMarginThreshold:.1f} pts). "
                f"Strongest weighted contributor: {top_dim.label} ({top_dim.weightedContribution:.2f} pts); "
                f"lowest normalized dimension: {weakest_dim.label} ({weakest_dim.normalizedScore:.1f}/100)."
            )
            sensitivity_text = (
                f"Leads #1 in raw weighted score by +{raw_lead:.2f} pts; lowering hybridMarginThreshold "
                f"to <= {raw_lead:.2f} pts or increasing weights on {top_dim.label} past a "
                f"{workload.hybridMarginThreshold:.1f}-pt lead would promote it to #1."
            )
            tradeoff_text = (
                f"Placed below #1 single-cloud candidate because hybrid lead ({raw_lead:.2f} pts) "
                f"did not exceed configured hybrid margin threshold ({workload.hybridMarginThreshold:.1f} pts)."
            )
        elif rank_idx == 1:
            ranking_text = (
                f"Ranked #1 with score {item['total_score']:.2f}/100 under current weights. "
                f"Strongest weighted contributor: {top_dim.label} ({top_dim.weightedContribution:.2f} pts); "
                f"lowest normalized dimension: {weakest_dim.label} ({weakest_dim.normalizedScore:.1f}/100)."
            )
            sensitivity_text = (
                "Increasing weight on Cost or Operational Simplicity widens single-cloud advantage; "
                "raising Reliability/Capability weights or setting hybridMarginThreshold=0 can shift hybrid placement."
            )
            tradeoff_text = None
        else:
            gap_to_top = round(max(0.0, rank1_score - item["total_score"]), 2)
            ranking_text = (
                f"Ranked #{rank_idx} with score {item['total_score']:.2f}/100 under current weights. "
                f"Strongest weighted contributor: {top_dim.label} ({top_dim.weightedContribution:.2f} pts); "
                f"lowest normalized dimension: {weakest_dim.label} ({weakest_dim.normalizedScore:.1f}/100)."
            )
            sensitivity_text = (
                f"Trails #1 by {gap_to_top:.2f} pts; increasing weight on {top_dim.label} or lowering cost differences could alter its rank."
            )
            tradeoff_text = None

        explanations = [
            ExplanationResponse(
                kind="ranking",
                reasonCode="WEIGHTED_CRITERIA_SUMMARY",
                explanation=ranking_text,
            ),
            ExplanationResponse(
                kind="sensitivity",
                reasonCode="WHAT_COULD_CHANGE_RESULT",
                explanation=sensitivity_text,
            ),
        ]
        if tradeoff_text:
            explanations.append(
                ExplanationResponse(
                    kind="tradeoff",
                    reasonCode="HYBRID_MARGIN_THRESHOLD",
                    explanation=tradeoff_text,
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
    if previous_top_name:
        ranking_changed = (best_candidate is None) or (previous_top_name != best_candidate.name)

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
