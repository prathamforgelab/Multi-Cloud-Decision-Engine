"""Tests for shared 2D/3D graph serialization, Terraform generation/validation, project delete, and serverless DB guard."""

import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.db.base import _normalize_db_url_and_args, reset_engine_cache
from app.db.migrations import reset_initialization_cache
from app.main import create_app


def test_graph_terraform_and_project_deletion_flow(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    demo = client.post("/v1/demo/load", headers=auth_headers).json()
    pid = demo["projectId"]
    prof = demo["profiles"][0]

    # Edit a finding status
    finding_id = demo["latestAnalysisRun"]["findings"][0]["findingId"]
    patched = client.patch(
        f"/v1/projects/{pid}/findings/{finding_id}",
        json={"userStatus": "confirmed", "editedNotes": "Verified Express API"},
        headers=auth_headers,
    )
    assert patched.status_code == 200
    assert patched.json()["userStatus"] == "confirmed"

    # Confirm profile and generate recommendations
    client.put(
        f"/v1/projects/{pid}/requirement-profiles",
        json={
            "workload": prof["workload"],
            "weights": prof["weights"],
            "sourcesMap": prof["sourcesMap"],
            "notes": "Confirmed",
            "confirm": True,
        },
        headers=auth_headers,
    )
    rec = client.post(
        f"/v1/projects/{pid}/recommendations", json={}, headers=auth_headers
    ).json()
    top_arch = rec["feasibleCandidates"][0]
    arch_id = top_arch["architectureId"]

    # Shared graph endpoint returns stable node IDs and edge boundary metadata
    graph_resp = client.get(f"/v1/architectures/{arch_id}/graph", headers=auth_headers)
    assert graph_resp.status_code == 200
    graph = graph_resp.json()
    node_ids = {n["id"] for n in graph["nodes"]}
    assert {"node_ingress", "node_api", "node_db", "node_storage"}.issubset(node_ids)
    for edge in graph["edges"]:
        assert edge["source"] in node_ids
        assert edge["target"] in node_ids

    # Hybrid candidate exposes cross-provider boundary edges
    hybrid_arch = next(c for c in rec["feasibleCandidates"] if c["hybrid"])
    hybrid_graph = client.get(
        f"/v1/architectures/{hybrid_arch['architectureId']}/graph",
        headers=auth_headers,
    ).json()
    assert any(e["crossesProviderBoundary"] is True for e in hybrid_graph["edges"])

    # Invalid slug rejected by Terraform allowlist validator
    bad_tf = client.post(
        f"/v1/architectures/{arch_id}/terraform",
        json={"projectSlug": "BAD_SLUG; rm -rf /"},
        headers=auth_headers,
    )
    assert bad_tf.status_code == 422

    # Valid Terraform generation
    good_tf = client.post(
        f"/v1/architectures/{arch_id}/terraform",
        json={"projectSlug": "psit-demo-api"},
        headers=auth_headers,
    )
    assert good_tf.status_code == 201
    artifact = good_tf.json()
    assert artifact["supported"] is True
    assert set(artifact["files"].keys()) == {
        "main.tf",
        "variables.tf",
        "outputs.tf",
        "versions.tf",
        "README.md",
        "validation-report.json",
    }
    report = artifact["validationReport"]
    assert report["result"] in {"passed_static", "passed_cli"}
    generated_by_pattern = {top_arch["patternId"]: artifact}

    # Report endpoint & ZIP download
    rep_resp = client.get(
        f"/v1/artifacts/{artifact['artifactId']}/validation-report",
        headers=auth_headers,
    )
    assert rep_resp.status_code == 200
    dl_resp = client.get(
        f"/v1/artifacts/{artifact['artifactId']}/download",
        headers=auth_headers,
    )
    assert dl_resp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(dl_resp.content), "r") as zf:
        assert "main.tf" in zf.namelist()
        assert "validation-report.json" in zf.namelist()

    # Generate and statically validate Terraform across all other feasible patterns (AWS, Azure, Hybrid)
    for other_arch in rec["feasibleCandidates"]:
        if other_arch["patternId"] and other_arch["architectureId"] != arch_id:
            other_tf = client.post(
                f"/v1/architectures/{other_arch['architectureId']}/terraform",
                json={"projectSlug": "psit-demo-api"},
                headers=auth_headers,
            )
            assert other_tf.status_code == 201
            other_art = other_tf.json()
            assert other_art["supported"] is True
            assert other_art["validationReport"]["result"] in {"passed_static", "passed_cli"}
            assert "Review only — no plan/apply/deployment" in other_art["files"]["README.md"]
            assert "resource " in other_art["files"]["main.tf"]
            generated_by_pattern[other_arch["patternId"]] = other_art

    # Google v6 provider schema regression: require_ssl was removed in ~> 6.10 in favor of ssl_mode
    gcp_main = generated_by_pattern["single-gcp-web-api"]["files"]["main.tf"]
    assert 'ssl_mode     = "ENCRYPTED_ONLY"' in gcp_main
    assert "require_ssl" not in gcp_main

    # Verify /health, /v1/projects, and /v1/catalogue succeed when DB is configured
    h_ok = client.get("/health")
    assert h_ok.status_code == 200
    assert h_ok.json()["database"]["connected"] is True

    list_resp = client.get("/v1/projects", headers=auth_headers)
    assert list_resp.status_code == 200
    assert any(item["projectId"] == pid for item in list_resp.json())

    cat_resp = client.get("/v1/catalogue")
    assert cat_resp.status_code == 200
    assert len(cat_resp.json()["services"]) >= 18

    # Delete project cascades cleanly
    del_resp = client.delete(f"/v1/projects/{pid}", headers=auth_headers)
    assert del_resp.status_code == 204
    assert client.get(f"/v1/projects/{pid}", headers=auth_headers).status_code == 404
    assert client.get(f"/v1/architectures/{arch_id}/graph", headers=auth_headers).status_code == 404
    assert (
        client.get(
            f"/v1/artifacts/{artifact['artifactId']}/validation-report",
            headers=auth_headers,
        ).status_code
        == 404
    )


def test_serverless_without_database_url_refuses_local_sqlite(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VERCEL", "1")
    for env_key in (
        "DATABASE_URL",
        "DATABASE_POSTGRES_URL",
        "POSTGRES_URL",
        "DATABASE_POSTGRES_PRISMA_URL",
        "POSTGRES_PRISMA_URL",
        "DATABASE_POSTGRES_URL_NON_POOLING",
        "POSTGRES_URL_NON_POOLING",
    ):
        monkeypatch.delenv(env_key, raising=False)
    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()

    cfg = Settings()
    assert cfg.is_serverless is True
    assert cfg.effective_database_url is None
    assert cfg.database_url_source == "unconfigured"

    app = create_app()
    with TestClient(app) as tc:
        h = tc.get("/health")
        assert h.status_code == 200
        assert h.json()["database"]["configured"] is False
        p = tc.get("/v1/projects")
        assert p.status_code == 503
        assert p.json()["error"]["code"] == "DATABASE_NOT_CONFIGURED"

    get_settings.cache_clear()
    reset_engine_cache()
    reset_initialization_cache()


def test_supabase_fallback_env_and_pg8000_url_normalization(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv(
        "DATABASE_POSTGRES_URL",
        "postgres://user:pass@aws-0-ap-south-1.pooler.supabase.com:6543/postgres?sslmode=require&supa=base-pooler.x&pgbouncer=true&application_name=mcde",
    )
    get_settings.cache_clear()

    cfg = Settings()
    assert cfg.database_url_source == "DATABASE_POSTGRES_URL"
    assert cfg.effective_database_url is not None

    norm_url, connect_args, dialect = _normalize_db_url_and_args(cfg.effective_database_url)
    assert dialect == "postgresql"
    assert norm_url.startswith("postgresql+pg8000://")
    assert "supa=" not in norm_url
    assert "pgbouncer=" not in norm_url
    assert "sslmode=" not in norm_url
    assert "application_name=mcde" in norm_url
    assert "ssl_context" in connect_args

    # Explicit DATABASE_URL always takes precedence over Supabase fallback variables
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@db.example.com:5432/app?sslmode=verify-full")
    cfg_primary = Settings()
    assert cfg_primary.database_url_source == "DATABASE_URL"
    norm_primary, primary_args, _ = _normalize_db_url_and_args(cfg_primary.effective_database_url or "")
    assert norm_primary == "postgresql+pg8000://u:p@db.example.com:5432/app"
    assert "ssl_context" in primary_args

    get_settings.cache_clear()
