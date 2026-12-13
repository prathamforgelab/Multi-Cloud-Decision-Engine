"""Regression tests for decision engine Phase 1 correctness fixes."""

from fastapi.testclient import TestClient

from app.db.base import get_engine_and_sessionmaker
from app.db.models import PriceRecord, Provider, Region, RequirementProfile, Service
from app.services.engine import (
    CANDIDATE_BLUEPRINTS,
    CandidateBlueprint,
    _compute_availability_metrics,
    _evaluate_hard_constraints,
    _select_region_for_service,
    generate_recommendations,
)
from app.schemas.domain import ScoringWeights, WorkloadSpec


def _confirm_profile(
    client: TestClient,
    auth_headers: dict[str, str],
    pid: str,
    workload: dict,
    weights: dict | None = None,
) -> None:
    prof_weights = weights or {
        "cost": 30,
        "capabilityFit": 25,
        "reliability": 15,
        "securityAlignment": 15,
        "regionalPerformanceFit": 10,
        "operationalSimplicity": 5,
    }
    resp = client.put(
        f"/v1/projects/{pid}/requirement-profiles",
        json={
            "workload": workload,
            "weights": prof_weights,
            "sourcesMap": {"peakRequestsPerSecond": "user-entered"},
            "notes": "Regression confirmation",
            "confirm": True,
        },
        headers=auth_headers,
    )
    assert resp.status_code == 200


def test_incomplete_cost_estimate_rejected_under_hard_budget(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    demo = client.post("/v1/demo/load", headers=auth_headers).json()
    pid = demo["projectId"]
    workload = dict(demo["profiles"][0]["workload"])
    # Set generous ceiling well above hybrid subtotal (~11,200 INR), with hard budget ON
    workload["monthlyBudgetINR"] = 50000
    workload["budgetIsHardConstraint"] = True
    _confirm_profile(client, auth_headers, pid, workload)

    rec = client.post(f"/v1/projects/{pid}/recommendations", json={}, headers=auth_headers).json()
    aws_gcp = next(
        c for c in rec["excludedCandidates"] if c["name"] == "AWS + GCP Pairwise Hybrid"
    )
    codes = {e["reasonCode"] for e in aws_gcp["explanations"]}
    assert aws_gcp["estimateStatus"] == "incomplete"
    assert "BUDGET_ESTIMATE_INCOMPLETE" in codes
    assert aws_gcp["feasible"] is False

    # Now remove one AWS price record and ensure AWS single-cloud ALSO fails hard budget
    _eng, sf, _dialect = get_engine_and_sessionmaker()
    assert sf is not None
    with sf() as db:
        db.query(PriceRecord).filter(PriceRecord.service_id == "aws_compute_apprunner").delete()
        db.commit()

    rec2 = client.post(f"/v1/projects/{pid}/recommendations", json={}, headers=auth_headers).json()
    aws_single = next(
        c for c in rec2["excludedCandidates"] if c["name"] == "AWS Single-Cloud Architecture"
    )
    assert aws_single["estimateStatus"] == "incomplete"
    assert "BUDGET_ESTIMATE_INCOMPLETE" in {e["reasonCode"] for e in aws_single["explanations"]}


def test_explicit_encryption_unknown_and_unsupported_security_capabilities(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    demo = client.post("/v1/demo/load", headers=auth_headers).json()
    pid = demo["projectId"]
    workload = dict(demo["profiles"][0]["workload"])
    workload["security"] = [
        "encryption-at-rest",
        "encryption-in-transit",
        "fips-140-3-hsm",
    ]
    _confirm_profile(client, auth_headers, pid, workload)

    rec = client.post(f"/v1/projects/{pid}/recommendations", json={}, headers=auth_headers).json()
    # Unsupported custom security capability must prevent silent pass for all candidates
    assert rec["feasibleCount"] == 0
    for c in rec["excludedCandidates"]:
        codes = {e["reasonCode"] for e in c["explanations"]}
        assert "SECURITY_CAPABILITY_UNSUPPORTED" in codes

    # Explicitly test encryption-at-rest False & encryption-in-transit False via direct engine helper
    bp = CandidateBlueprint(
        key="test_sec",
        name="Test Security Candidate",
        providers=("aws",),
        hybrid=False,
        pattern_id=None,
        role_map={},
        cross_cloud_supported=True,
    )
    roles = {
        "compute": {
            "provider": "aws",
            "serviceId": "aws_compute_apprunner",
            "serviceName": "Mock Compute",
            "regionId": "reg_1",
            "region": "ap-south-1",
            "regionMissing": False,
            "regionReason": None,
            "slaPct": 99.99,
            "encryptionAtRest": False,
            "encryptionInTransit": False,
            "managedIdentityOrSecrets": None,
            "capabilityVerified": True,
            "attributes": {"sla_pct": 99.99},
        }
    }
    w_spec = WorkloadSpec(
        peakRequestsPerSecond=50,
        storageGB=50,
        monthlyEgressGB=50,
        monthlyBudgetINR=15000,
        security=["encryption-at-rest", "encryption-in-transit", "managed-identity-or-secrets"],
        requiredCapabilities=["compute"],
    )
    avail = _compute_availability_metrics(bp, roles)  # type: ignore[arg-type]
    failures = _evaluate_hard_constraints(bp, w_spec, roles, [], avail, 5000.0, "complete")  # type: ignore[arg-type]
    codes = {c for c, _ in failures}
    assert "ENCRYPTION_AT_REST_UNSUPPORTED" in codes
    assert "ENCRYPTION_IN_TRANSIT_UNSUPPORTED" in codes
    assert "UNKNOWN_REQUIRES_REVIEW" in codes


def test_missing_sla_and_component_vs_composite_architecture_availability(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    demo = client.post("/v1/demo/load", headers=auth_headers).json()
    pid = demo["projectId"]

    # Case 1: Component SLA is >= 99.95% on compute/db/ingress, so serial composite
    # availability (0.9995 * 0.9995 * 0.9999 ~= 99.89%) is BELOW 99.95% hard requirement!
    workload = dict(demo["profiles"][0]["workload"])
    workload["allowedProviders"] = ["gcp"]
    workload["maxProviders"] = 1
    workload["availabilityPreference"] = "99.95%"
    workload["availabilityMode"] = "hard_requirement"
    _confirm_profile(client, auth_headers, pid, workload)

    rec = client.post(f"/v1/projects/{pid}/recommendations", json={}, headers=auth_headers).json()
    assert rec["feasibleCount"] == 0
    gcp_excl = next(
        c for c in rec["excludedCandidates"] if c["name"] == "GCP Single-Cloud Architecture"
    )
    avail_exp = next(
        e for e in gcp_excl["explanations"] if e["reasonCode"] == "AVAILABILITY_UNSUPPORTED"
    )
    assert "composite architecture availability" in avail_exp["explanation"].lower()

    # Case 2: Null out compute SLA metadata -> hard requirement fails with AVAILABILITY_UNKNOWN
    _eng, sf, _dialect = get_engine_and_sessionmaker()
    assert sf is not None
    with sf() as db:
        svc = db.get(Service, "gcp_compute_cloudrun")
        assert svc is not None
        attrs = dict(svc.attributes_json or {})
        attrs["sla_pct"] = None
        svc.attributes_json = attrs
        db.commit()

    rec_missing = client.post(
        f"/v1/projects/{pid}/recommendations", json={}, headers=auth_headers
    ).json()
    gcp_unknown = next(
        c for c in rec_missing["excludedCandidates"] if c["name"] == "GCP Single-Cloud Architecture"
    )
    assert "AVAILABILITY_UNKNOWN" in {e["reasonCode"] for e in gcp_unknown["explanations"]}

    # Even in preference mode, missing SLA is scored conservatively at 0.0 on reliability
    workload["availabilityMode"] = "preference"
    _confirm_profile(client, auth_headers, pid, workload)
    rec_pref = client.post(
        f"/v1/projects/{pid}/recommendations", json={}, headers=auth_headers
    ).json()
    gcp_feasible = next(
        c for c in rec_pref["feasibleCandidates"] if c["name"] == "GCP Single-Cloud Architecture"
    )
    rel_dim = next(d for d in gcp_feasible["scoreDimensions"] if d["dimension"] == "reliability")
    assert rel_dim["normalizedScore"] == 0.0


def test_per_service_region_restriction_and_missing_service_safety(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    demo = client.post("/v1/demo/load", headers=auth_headers).json()
    pid = demo["projectId"]
    workload = dict(demo["profiles"][0]["workload"])
    workload["preferredCountry"] = "IN"
    workload["allowedProviders"] = ["aws"]
    workload["maxProviders"] = 1
    _confirm_profile(client, auth_headers, pid, workload)

    _eng, sf, _dialect = get_engine_and_sessionmaker()
    assert sf is not None
    with sf() as db:
        aws_prov = db.query(Provider).filter(Provider.code == "aws").one()
        in_regions = (
            db.query(Region)
            .filter(Region.provider_id == aws_prov.provider_id, Region.is_india_region.is_(True))
            .all()
        )
        assert len(in_regions) >= 1
        # Test _select_region_for_service rejects when service only supports us-east-1
        reg, err = _select_region_for_service("aws", "IN", {"aws": in_regions}, ["us-east-1"])
        assert reg is None and err is not None

        # Restrict aws_compute_apprunner in DB to us-east-1 only and verify RESIDENCY_UNSUPPORTED
        svc = db.get(Service, "aws_compute_apprunner")
        assert svc is not None
        attrs = dict(svc.attributes_json or {})
        attrs["regions"] = ["us-east-1"]
        svc.attributes_json = attrs
        db.commit()

    rec = client.post(f"/v1/projects/{pid}/recommendations", json={}, headers=auth_headers).json()
    assert rec["feasibleCount"] == 0
    aws_excl = next(
        c for c in rec["excludedCandidates"] if c["name"] == "AWS Single-Cloud Architecture"
    )
    assert "RESIDENCY_UNSUPPORTED" in {e["reasonCode"] for e in aws_excl["explanations"]}

    # Also test deleting an entire service row does not raise StopIteration/KeyError
    with sf() as db:
        db.query(Service).filter(Service.service_id == "aws_compute_apprunner").delete()
        db.commit()

    rec_missing_svc = client.post(
        f"/v1/projects/{pid}/recommendations", json={}, headers=auth_headers
    ).json()
    aws_missing = next(
        c for c in rec_missing_svc["excludedCandidates"] if c["name"] == "AWS Single-Cloud Architecture"
    )
    assert "MANDATORY_CAPABILITY_ABSENT" in {e["reasonCode"] for e in aws_missing["explanations"]}


def test_hybrid_margin_explanation_consistency_and_extreme_workloads(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    demo = client.post("/v1/demo/load", headers=auth_headers).json()
    pid = demo["projectId"]
    workload = dict(demo["profiles"][0]["workload"])
    # High margin threshold ensures if hybrid leads by a small margin, single-cloud retains #1
    workload["hybridMarginThreshold"] = 25.0
    _confirm_profile(client, auth_headers, pid, workload)

    _eng2, sf, _dialect = get_engine_and_sessionmaker()
    assert sf is not None
    with sf() as db:
        # Boost AWS+GCP hybrid services' capability/security scores slightly via attributes so it
        # beats single-cloud in raw score by a small margin (< 25 pts) and triggers policy promotion.
        gcp_db = db.get(Service, "gcp_db_cloudsql_postgres")
        aws_cmp = db.get(Service, "aws_compute_apprunner")
        assert gcp_db is not None and aws_cmp is not None
        for svc in (gcp_db, aws_cmp):
            a = dict(svc.attributes_json or {})
            a["capability_fit_score"] = 99
            a["security_score"] = 99
            a["ops_simplicity_score"] = 98
            svc.attributes_json = a
        profile = (
            db.query(RequirementProfile)
            .filter(RequirementProfile.project_id == pid)
            .order_by(RequirementProfile.version.desc())
            .first()
        )
        assert profile is not None
        rec_policy = generate_recommendations(
            db,
            pid,
            profile,
            weights_override=ScoringWeights(
                cost=0,
                capabilityFit=50,
                reliability=20,
                securityAlignment=20,
                regionalPerformanceFit=10,
                operationalSimplicity=0,
            ),
            previous_top_name="Old Candidate",
        )
        db.commit()

    assert len(rec_policy.feasibleCandidates) >= 2
    for c in rec_policy.feasibleCandidates:
        # Verify score sum matches displayed totalScore cleanly
        assert abs(c.totalScore - round(sum(d.weightedContribution for d in c.scoreDimensions), 2)) < 0.02
        # Never allow broken negative margin strings like "Trails #1 by -"
        for exp in c.explanations:
            assert "by -" not in exp.explanation

    # Verify extreme workloads stay finite and deterministic
    workload_extreme = dict(workload)
    workload_extreme["peakRequestsPerSecond"] = 50000
    workload_extreme["storageGB"] = 100000
    workload_extreme["monthlyEgressGB"] = 500000
    workload_extreme["hybridMarginThreshold"] = 5.0
    _confirm_profile(client, auth_headers, pid, workload_extreme)
    rec_ext = client.post(
        f"/v1/projects/{pid}/recommendations",
        json={"previousTopArchitectureName": rec_policy.feasibleCandidates[0].name},
        headers=auth_headers,
    ).json()
    for c in rec_ext["feasibleCandidates"]:
        assert 0.0 <= c["totalScore"] <= 100.0
        summed = round(sum(d["weightedContribution"] for d in c["scoreDimensions"]), 2)
        assert abs(c["totalScore"] - summed) < 0.02
        assert all(li["monthlyINR"] >= 0 for li in c["costBreakdown"] if li["monthlyINR"] is not None)
    assert len(CANDIDATE_BLUEPRINTS) == 6
