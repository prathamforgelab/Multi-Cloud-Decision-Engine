"""Tests for profile confirmation gate, hard constraints, scoring reproducibility, and costs."""

from fastapi.testclient import TestClient


def test_recommendations_blocked_until_profile_confirmed(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    demo = client.post("/v1/demo/load", headers=auth_headers)
    assert demo.status_code == 201
    pid = demo.json()["projectId"]

    blocked = client.post(f"/v1/projects/{pid}/recommendations", json={}, headers=auth_headers)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "PROFILE_NOT_CONFIRMED"


def test_hard_constraints_unknowns_and_reproducible_scoring(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    demo = client.post("/v1/demo/load", headers=auth_headers).json()
    pid = demo["projectId"]
    prof = demo["profiles"][0]

    # Confirm default profile
    confirmed = client.put(
        f"/v1/projects/{pid}/requirement-profiles",
        json={
            "workload": prof["workload"],
            "weights": prof["weights"],
            "sourcesMap": prof["sourcesMap"],
            "notes": "Confirmed for deterministic test",
            "confirm": True,
        },
        headers=auth_headers,
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["isConfirmed"] is True

    rec1 = client.post(f"/v1/projects/{pid}/recommendations", json={}, headers=auth_headers)
    assert rec1.status_code == 200
    data1 = rec1.json()
    assert data1["feasibleCount"] == 4
    assert data1["excludedCount"] == 2

    # Check single-cloud candidates included and max 2 providers enforced
    for c in data1["feasibleCandidates"] + data1["excludedCandidates"]:
        assert len(c["providers"]) <= 2

    # Verify unknown security metadata does NOT silently pass mandatory managed-identity check
    excluded_codes = {
        c["name"]: [e["reasonCode"] for e in c["explanations"]]
        for c in data1["excludedCandidates"]
    }
    assert "UNKNOWN_REQUIRES_REVIEW" in excluded_codes["AWS + Azure Pairwise Hybrid"]
    assert "CROSS_CLOUD_INTEGRATION_UNSUPPORTED" in excluded_codes["Azure + GCP Pairwise Hybrid"]

    # Verify score reproducibility from displayed weighted contributions
    for c in data1["feasibleCandidates"]:
        summed = round(sum(d["weightedContribution"] for d in c["scoreDimensions"]), 2)
        assert abs(c["totalScore"] - summed) < 0.02

    # Verify hybrid models cross-provider egress AND flags incomplete interconnect meter
    hybrid = next(c for c in data1["feasibleCandidates"] if c["hybrid"])
    assert hybrid["estimateStatus"] == "incomplete"
    assert any("cross-provider" in li["meter"].lower() for li in hybrid["costBreakdown"])
    assert any(li["status"] == "unknown" for li in hybrid["costBreakdown"])

    # Verify deterministic replay with identical inputs
    rec2 = client.post(
        f"/v1/projects/{pid}/recommendations", json={}, headers=auth_headers
    ).json()
    assert [c["totalScore"] for c in rec2["feasibleCandidates"]] == [
        c["totalScore"] for c in data1["feasibleCandidates"]
    ]


def test_weight_normalization_and_provider_exclusion(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    demo = client.post("/v1/demo/load", headers=auth_headers).json()
    pid = demo["projectId"]
    prof = demo["profiles"][0]
    workload = dict(prof["workload"])
    workload["allowedProviders"] = ["aws"]
    workload["maxProviders"] = 1
    workload["availabilityPreference"] = "99.99%"
    workload["availabilityMode"] = "hard_requirement"

    # Weights that do not sum to 100 should normalize cleanly without divide-by-zero
    client.put(
        f"/v1/projects/{pid}/requirement-profiles",
        json={
            "workload": workload,
            "weights": {
                "cost": 60,
                "capabilityFit": 20,
                "reliability": 20,
                "securityAlignment": 20,
                "regionalPerformanceFit": 0,
                "operationalSimplicity": 0,
            },
            "sourcesMap": prof["sourcesMap"],
            "notes": "Strict 99.99% availability + AWS only",
            "confirm": True,
        },
        headers=auth_headers,
    )
    rec = client.post(f"/v1/projects/{pid}/recommendations", json={}, headers=auth_headers).json()
    # Single-region 99.95% AWS App Runner fixture cannot satisfy hard 99.99% availability
    assert rec["feasibleCount"] == 0
    aws_excl = next(c for c in rec["excludedCandidates"] if c["name"] == "AWS Single-Cloud Architecture")
    codes = [e["reasonCode"] for e in aws_excl["explanations"]]
    assert "AVAILABILITY_UNSUPPORTED" in codes

    # Relax availability to preference and verify AWS Single-Cloud is #1 and non-AWS excluded
    workload["availabilityMode"] = "preference"
    client.put(
        f"/v1/projects/{pid}/requirement-profiles",
        json={
            "workload": workload,
            "weights": {
                "cost": 60,
                "capabilityFit": 20,
                "reliability": 20,
                "securityAlignment": 20,
                "regionalPerformanceFit": 0,
                "operationalSimplicity": 0,
            },
            "sourcesMap": prof["sourcesMap"],
            "notes": "AWS only",
            "confirm": True,
        },
        headers=auth_headers,
    )
    rec2 = client.post(
        f"/v1/projects/{pid}/recommendations", json={}, headers=auth_headers
    ).json()
    assert rec2["feasibleCount"] == 1
    assert rec2["feasibleCandidates"][0]["name"] == "AWS Single-Cloud Architecture"
    # Total normalized weights sum to 1.0
    norm_sum = sum(d["normalizedWeight"] for d in rec2["feasibleCandidates"][0]["scoreDimensions"])
    assert abs(norm_sum - 1.0) < 0.01
