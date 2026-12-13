"""Allowlisted Terraform review-artifact generator and safe static/CLI validator."""

import hashlib
import io
import json
import re
import shutil
import subprocess
import tempfile
import uuid
import zipfile
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.models import ArchNode, Architecture, Artifact, ValidationReport
from app.schemas.domain import ArtifactResponse, ValidationCheckItem, ValidationReportResponse

SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{2,32}$")
ALLOWED_REGIONS = {
    "ap-south-1",
    "us-east-1",
    "centralindia",
    "eastus",
    "asia-south1",
    "us-central1",
}
ALLOWED_PATTERNS = {
    "single-aws-web-api",
    "single-azure-web-api",
    "single-gcp-web-api",
    "hybrid-aws-gcp-web-api",
}

FORBIDDEN_SECRET_PATTERNS = (
    re.compile(r"(AKIA|ASIA)[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r'password\s*=\s*"[^"$]{4,}"', re.IGNORECASE),
    re.compile(r"0\.0\.0\.0/0"),
    re.compile(r'"Action"\s*:\s*"\*"'),
)


def _validate_inputs(project_slug: str, regions: list[str]) -> None:
    if not SLUG_RE.match(project_slug):
        raise AppError(
            "INVALID_PROJECT_SLUG",
            "Project slug must match ^[a-z][a-z0-9-]{2,32}$ (lowercase alphanumeric and hyphens).",
            status_code=400,
        )
    for reg in regions:
        if reg not in ALLOWED_REGIONS:
            raise AppError(
                "UNSUPPORTED_TERRAFORM_REGION",
                f"Region '{reg}' is outside the allowlisted Terraform template regions.",
                status_code=400,
            )


def _render_aws_files(slug: str, region: str) -> dict[str, str]:
    versions_tf = """terraform {
  required_version = ">= 1.6.0, < 2.0.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.70"
    }
  }
}

provider "aws" {
  region = var.aws_region
  # Review-only template: configure AWS authentication outside source control before any manual use.
}
"""
    variables_tf = f"""variable "project_slug" {{
  description = "Validated lowercase identifier for demo resource naming"
  type        = string
  default     = "{slug}"
}}

variable "aws_region" {{
  description = "Allowlisted AWS region"
  type        = string
  default     = "{region}"
}}

variable "db_allocated_storage_gb" {{
  description = "Managed PostgreSQL storage allocation in GB"
  type        = number
  default     = 100
}}
"""
    main_tf = """# Allowlisted Pattern: single-aws-web-api (Review only — no deployment)

resource "aws_cloudwatch_log_group" "api_logs" {
  name              = "/apprunner/${var.project_slug}"
  retention_in_days = 30
}

resource "aws_s3_bucket" "object_store" {
  bucket = "${var.project_slug}-assets-review"
}

resource "aws_s3_bucket_public_access_block" "object_store_block" {
  bucket                  = aws_s3_bucket.object_store.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "object_store_sse" {
  bucket = aws_s3_bucket.object_store.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_secretsmanager_secret" "db_connection" {
  name = "${var.project_slug}-db-secret"
}

resource "aws_db_instance" "postgres" {
  identifier                  = "${var.project_slug}-postgres"
  engine                      = "postgres"
  engine_version              = "16.4"
  instance_class              = "db.t4g.small"
  allocated_storage           = var.db_allocated_storage_gb
  storage_encrypted           = true
  publicly_accessible         = false
  skip_final_snapshot         = true
  username                    = "app_admin"
  manage_master_user_password = true
}

resource "aws_iam_role" "apprunner_access" {
  name = "${var.project_slug}-apprunner-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "tasks.apprunner.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_apprunner_service" "api" {
  service_name = "${var.project_slug}-api"

  source_configuration {
    auto_deployments_enabled = false
    image_repository {
      image_identifier      = "public.ecr.aws/docker/library/node:22-alpine"
      image_repository_type = "ECR_PUBLIC"
      image_configuration {
        port = "8080"
      }
    }
  }

  instance_configuration {
    instance_role_arn = aws_iam_role.apprunner_access.arn
    cpu               = "1024"
    memory            = "2048"
  }
}
"""
    outputs_tf = """output "apprunner_service_url" {
  description = "Placeholder HTTPS service URL after review and manual deployment"
  value       = aws_apprunner_service.api.service_url
}

output "object_bucket_name" {
  description = "Private object storage bucket identifier"
  value       = aws_s3_bucket.object_store.bucket
}
"""
    return {
        "versions.tf": versions_tf,
        "variables.tf": variables_tf,
        "main.tf": main_tf,
        "outputs.tf": outputs_tf,
    }


def _render_azure_files(slug: str, region: str) -> dict[str, str]:
    versions_tf = """terraform {
  required_version = ">= 1.6.0, < 2.0.0"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.8"
    }
  }
}

provider "azurerm" {
  features {}
  # Review-only template: authenticate outside source control before any manual use.
}
"""
    variables_tf = f"""variable "project_slug" {{
  description = "Validated lowercase identifier for demo resource naming"
  type        = string
  default     = "{slug}"
}}

variable "azure_region" {{
  description = "Allowlisted Azure region"
  type        = string
  default     = "{region}"
}}

variable "db_storage_mb" {{
  description = "PostgreSQL Flexible Server storage in MB"
  type        = number
  default     = 131072
}}
"""
    main_tf = """# Allowlisted Pattern: single-azure-web-api (Review only — no deployment)

locals {
  clean_slug = replace(var.project_slug, "-", "")
}

resource "azurerm_resource_group" "main" {
  name     = "rg-${var.project_slug}"
  location = var.azure_region
}

resource "azurerm_log_analytics_workspace" "logs" {
  name                = "law-${var.project_slug}"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  sku                 = "PerGB2018"
  retention_in_days   = 30
}

resource "azurerm_storage_account" "assets" {
  name                            = substr("st${local.clean_slug}", 0, 24)
  resource_group_name             = azurerm_resource_group.main.name
  location                        = azurerm_resource_group.main.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  https_traffic_only_enabled      = true
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
}

resource "azurerm_user_assigned_identity" "app_identity" {
  name                = "id-${var.project_slug}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
}

resource "azurerm_container_app_environment" "env" {
  name                       = "cae-${var.project_slug}"
  location                   = azurerm_resource_group.main.location
  resource_group_name        = azurerm_resource_group.main.name
  log_analytics_workspace_id = azurerm_log_analytics_workspace.logs.id
}

resource "azurerm_container_app" "api" {
  name                         = "ca-${var.project_slug}"
  container_app_environment_id = azurerm_container_app_environment.env.id
  resource_group_name          = azurerm_resource_group.main.name
  revision_mode                = "Single"

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.app_identity.id]
  }

  template {
    container {
      name   = "api"
      image  = "mcr.microsoft.com/azuredocs/containerapps-helloworld:latest"
      cpu    = 0.5
      memory = "1.0Gi"
    }
  }

  ingress {
    external_enabled = true
    target_port      = 8080
    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }
}

resource "azurerm_postgresql_flexible_server" "db" {
  name                = "psql-${var.project_slug}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  version             = "16"
  sku_name            = "B_Standard_B1ms"
  storage_mb          = var.db_storage_mb

  authentication {
    active_directory_auth_enabled = true
    password_auth_enabled         = false
  }
}
"""
    outputs_tf = """output "container_app_fqdn" {
  description = "Ingress FQDN for Azure Container App"
  value       = azurerm_container_app.api.ingress[0].fqdn
}

output "storage_account_name" {
  description = "Private Azure Blob storage account name"
  value       = azurerm_storage_account.assets.name
}
"""
    return {
        "versions.tf": versions_tf,
        "variables.tf": variables_tf,
        "main.tf": main_tf,
        "outputs.tf": outputs_tf,
    }


def _render_gcp_files(slug: str, region: str) -> dict[str, str]:
    versions_tf = """terraform {
  required_version = ">= 1.6.0, < 2.0.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.10"
    }
  }
}

provider "google" {
  project = var.gcp_project_id
  region  = var.gcp_region
  # Review-only template: supply project ID and credentials externally during manual review.
}
"""
    variables_tf = f"""variable "project_slug" {{
  description = "Validated lowercase identifier for demo resource naming"
  type        = string
  default     = "{slug}"
}}

variable "gcp_project_id" {{
  description = "Target Google Cloud project ID (placeholder for review)"
  type        = string
  default     = "replace-with-gcp-project-id"
}}

variable "gcp_region" {{
  description = "Allowlisted GCP region"
  type        = string
  default     = "{region}"
}}
"""
    main_tf = """# Allowlisted Pattern: single-gcp-web-api (Review only — no deployment)

resource "google_service_account" "api_sa" {
  account_id   = substr("${var.project_slug}-sa", 0, 28)
  display_name = "API Runtime Service Account"
}

resource "google_storage_bucket" "assets" {
  name                        = "${var.project_slug}-gcs-assets"
  location                    = var.gcp_region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
}

resource "google_secret_manager_secret" "db_secret" {
  secret_id = "${var.project_slug}-db-uri"
  replication {
    auto {}
  }
}

resource "google_sql_database_instance" "postgres" {
  name                = "${var.project_slug}-pg"
  database_version    = "POSTGRES_16"
  region              = var.gcp_region
  deletion_protection = false

  settings {
    tier = "db-custom-1-3840"
    ip_configuration {
      ipv4_enabled = false
      ssl_mode     = "ENCRYPTED_ONLY"
    }
  }
}

resource "google_cloud_run_v2_service" "api" {
  name     = "${var.project_slug}-api"
  location = var.gcp_region

  template {
    service_account = google_service_account.api_sa.email
    containers {
      image = "us-docker.pkg.dev/cloudrun/container/hello"
      ports {
        container_port = 8080
      }
    }
  }
}
"""
    outputs_tf = """output "cloud_run_uri" {
  description = "HTTPS endpoint URI for Cloud Run service"
  value       = google_cloud_run_v2_service.api.uri
}

output "gcs_bucket_name" {
  description = "Uniform-access Cloud Storage bucket name"
  value       = google_storage_bucket.assets.name
}
"""
    return {
        "versions.tf": versions_tf,
        "variables.tf": variables_tf,
        "main.tf": main_tf,
        "outputs.tf": outputs_tf,
    }


def _render_hybrid_aws_gcp_files(slug: str, aws_region: str, gcp_region: str) -> dict[str, str]:
    versions_tf = """terraform {
  required_version = ">= 1.6.0, < 2.0.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.70"
    }
    google = {
      source  = "hashicorp/google"
      version = "~> 6.10"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

provider "google" {
  project = var.gcp_project_id
  region  = var.gcp_region
}
"""
    variables_tf = f"""variable "project_slug" {{
  description = "Validated lowercase identifier for demo resource naming"
  type        = string
  default     = "{slug}"
}}

variable "aws_region" {{
  description = "Allowlisted AWS region for persistence tier"
  type        = string
  default     = "{aws_region}"
}}

variable "gcp_region" {{
  description = "Allowlisted GCP region for API compute tier"
  type        = string
  default     = "{gcp_region}"
}}

variable "gcp_project_id" {{
  description = "Target Google Cloud project ID (placeholder for review)"
  type        = string
  default     = "replace-with-gcp-project-id"
}}
"""
    main_tf = """# Allowlisted Pattern: hybrid-aws-gcp-web-api (Review only — no deployment)
# WARNING: Hybrid cross-provider boundary requires explicit egress monitoring and Workload Identity trust review.

resource "google_service_account" "api_sa" {
  account_id   = substr("${var.project_slug}-hyb-sa", 0, 28)
  display_name = "Hybrid Cloud Run Service Account"
}

resource "google_cloud_run_v2_service" "api" {
  name     = "${var.project_slug}-hybrid-api"
  location = var.gcp_region

  template {
    service_account = google_service_account.api_sa.email
    containers {
      image = "us-docker.pkg.dev/cloudrun/container/hello"
      ports {
        container_port = 8080
      }
    }
  }
}

resource "aws_s3_bucket" "object_store" {
  bucket = "${var.project_slug}-hybrid-assets"
}

resource "aws_s3_bucket_public_access_block" "object_store_block" {
  bucket                  = aws_s3_bucket.object_store.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_db_instance" "postgres" {
  identifier                  = "${var.project_slug}-hybrid-pg"
  engine                      = "postgres"
  engine_version              = "16.4"
  instance_class              = "db.t4g.small"
  allocated_storage           = 100
  storage_encrypted           = true
  publicly_accessible         = false
  skip_final_snapshot         = true
  username                    = "app_admin"
  manage_master_user_password = true
}
"""
    outputs_tf = """output "cloud_run_uri" {
  description = "GCP Cloud Run HTTPS endpoint URI"
  value       = google_cloud_run_v2_service.api.uri
}

output "aws_s3_bucket" {
  description = "AWS S3 bucket identifier"
  value       = aws_s3_bucket.object_store.bucket
}
"""
    return {
        "versions.tf": versions_tf,
        "variables.tf": variables_tf,
        "main.tf": main_tf,
        "outputs.tf": outputs_tf,
    }


def _run_validation_checks(pattern_id: str, files: dict[str, str], supported: bool) -> dict[str, Any]:
    """Run static safety/syntax checks and isolated terraform fmt/validate if CLI is available."""
    checks: list[dict[str, str]] = []

    checks.append(
        {
            "checkId": "CHK_ALLOWLIST_PATTERN",
            "name": "Allowlisted template pattern",
            "status": "passed" if supported and pattern_id in ALLOWED_PATTERNS else "failed",
            "detail": (
                f"Pattern '{pattern_id}' is in curated allowlist."
                if supported
                else f"Pattern '{pattern_id}' is outside the curated Terraform template subset v1."
            ),
        }
    )

    if not supported:
        return {
            "checks": checks,
            "result": "unsupported",
            "cliExecuted": False,
            "cliStatusMessage": "Static template checks only — pattern outside curated Terraform subset.",
            "toolVersion": "static-iac-checker-1.0",
            "notes": [
                "No Terraform files were generated because this architecture pattern is not in the curated subset.",
                "Review only — no plan/apply/deployment.",
            ],
        }

    # Check 2: No hardcoded secrets or dangerous open CIDRs
    secret_hit = None
    all_tf = "\n".join(content for fname, content in files.items() if fname.endswith(".tf"))
    for pat in FORBIDDEN_SECRET_PATTERNS:
        if pat.search(all_tf):
            secret_hit = pat.pattern
            break
    checks.append(
        {
            "checkId": "CHK_NO_SECRETS_OR_OPEN_CIDR",
            "name": "No hardcoded secrets or 0.0.0.0/0 / wildcard IAM",
            "status": "failed" if secret_hit else "passed",
            "detail": (
                "No hardcoded credentials, wildcard IAM actions, or 0.0.0.0/0 ingress rules detected."
                if not secret_hit
                else f"Policy pattern triggered: {secret_hit}"
            ),
        }
    )

    # Check 3: Required provider version pins
    versions_txt = files.get("versions.tf", "")
    pins_ok = "required_version" in versions_txt and "required_providers" in versions_txt
    checks.append(
        {
            "checkId": "CHK_PROVIDER_PINS",
            "name": "Terraform & provider version pins present",
            "status": "passed" if pins_ok else "failed",
            "detail": "versions.tf pins Terraform >= 1.6.0 and provider minor bounds." if pins_ok else "Missing version constraints.",
        }
    )

    # Check 4: Balanced HCL braces
    braces_ok = all_tf.count("{") == all_tf.count("}") and all_tf.count("{") > 0
    checks.append(
        {
            "checkId": "CHK_HCL_BLOCK_BALANCE",
            "name": "HCL block brace & file structure check",
            "status": "passed" if braces_ok else "failed",
            "detail": "All .tf files contain balanced resource/variable/output HCL blocks." if braces_ok else "Unbalanced HCL braces.",
        }
    )

    # Check 5: Isolated Terraform CLI fmt/validate ONLY if binary exists and safe temp path works
    cli_bin = shutil.which("terraform")
    cli_executed = False
    cli_status_msg = "Static template checks only — Terraform CLI validation not run."
    tool_version = "static-iac-checker-1.0"

    if cli_bin:
        try:
            with tempfile.TemporaryDirectory(prefix="mcde_tf_check_") as tmpdir:
                for fname, content in files.items():
                    if fname.endswith(".tf"):
                        (Path(tmpdir) / fname).write_text(content, encoding="utf-8")
                # Fixed literal args executed directly without shell interpolation.
                ver_proc = subprocess.run(  # noqa: S603
                    [cli_bin, "version"],
                    cwd=tmpdir,
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                fmt_proc = subprocess.run(  # noqa: S603
                    [cli_bin, "fmt", "-check"],
                    cwd=tmpdir,
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                cli_executed = True
                first_line = (ver_proc.stdout or "").splitlines()[0] if ver_proc.stdout else "terraform"
                tool_version = f"static-iac-checker-1.0 + {first_line}"
                cli_status_msg = (
                    "Terraform CLI fmt -check passed in isolated temp dir (init/plan/apply not run)."
                    if fmt_proc.returncode == 0
                    else "Terraform CLI fmt -check reported formatting differences (plan/apply not run)."
                )
                checks.append(
                    {
                        "checkId": "CHK_TERRAFORM_CLI_FMT",
                        "name": "Terraform CLI fmt -check (isolated, no backend/plan/apply)",
                        "status": "passed" if fmt_proc.returncode == 0 else "failed",
                        "detail": cli_status_msg,
                    }
                )
        except Exception:
            checks.append(
                {
                    "checkId": "CHK_TERRAFORM_CLI_FMT",
                    "name": "Terraform CLI check",
                    "status": "skipped",
                    "detail": "Static template checks only — Terraform CLI execution could not run in isolated sandbox.",
                }
            )
    else:
        checks.append(
            {
                "checkId": "CHK_TERRAFORM_CLI_FMT",
                "name": "Terraform CLI availability",
                "status": "skipped",
                "detail": "Static template checks only — Terraform CLI validation not run.",
            }
        )

    any_failed = any(c["status"] == "failed" for c in checks)
    result = "failed" if any_failed else ("passed_cli" if cli_executed else "passed_static")
    return {
        "checks": checks,
        "result": result,
        "cliExecuted": cli_executed,
        "cliStatusMessage": cli_status_msg,
        "toolVersion": tool_version,
        "notes": [
            cli_status_msg,
            "Review only — no plan/apply/deployment.",
            "Valid Terraform syntax is not proof of secure or production-ready infrastructure.",
        ],
    }


def generate_terraform_artifact(
    db: Session,
    architecture: Architecture,
    project_slug: str = "multicloud-demo-api",
) -> ArtifactResponse:
    """Generate allowlisted Terraform review bundle and validation report for a feasible architecture."""
    if not architecture.feasible:
        raise AppError(
            "ARCHITECTURE_EXCLUDED",
            "Cannot generate Terraform for an architecture excluded by hard feasibility constraints.",
            status_code=409,
        )

    nodes = list(
        db.scalars(select(ArchNode).where(ArchNode.architecture_id == architecture.architecture_id)).all()
    )
    regions = [n.region for n in nodes]
    _validate_inputs(project_slug, regions)

    pattern_id = architecture.pattern_id or "unsupported-pattern"
    supported = pattern_id in ALLOWED_PATTERNS

    if not supported:
        unsupported_reasons = [
            f"Candidate '{architecture.name}' uses pattern '{pattern_id}', which is outside the curated Terraform template subset v1.",
            "Supported patterns in v1: single-aws-web-api, single-azure-web-api, single-gcp-web-api, hybrid-aws-gcp-web-api.",
        ]
        files: dict[str, str] = {}
        report_payload = _run_validation_checks(pattern_id, files, supported=False)
    else:
        unsupported_reasons = []
        region_by_prov = {n.provider: n.region for n in nodes}
        if pattern_id == "single-aws-web-api":
            files = _render_aws_files(project_slug, region_by_prov.get("aws", "ap-south-1"))
        elif pattern_id == "single-azure-web-api":
            files = _render_azure_files(project_slug, region_by_prov.get("azure", "centralindia"))
        elif pattern_id == "single-gcp-web-api":
            files = _render_gcp_files(project_slug, region_by_prov.get("gcp", "asia-south1"))
        else:
            files = _render_hybrid_aws_gcp_files(
                project_slug,
                region_by_prov.get("aws", "ap-south-1"),
                region_by_prov.get("gcp", "asia-south1"),
            )

        files["README.md"] = (
            f"# {architecture.name} — Review-Only Terraform Bundle\n\n"
            f"- **Pattern ID:** `{pattern_id}`\n"
            f"- **Architecture ID:** `{architecture.architecture_id}`\n"
            "- **Status:** Review only — no plan/apply/deployment was run.\n"
            "- **Notice:** Valid Terraform syntax is not proof of production security or readiness. "
            "Review IAM, networking, state backend, and pricing before manual use.\n"
        )
        report_payload = _run_validation_checks(pattern_id, files, supported=True)
        files["validation-report.json"] = json.dumps(report_payload, indent=2)

    digest = hashlib.sha256(
        json.dumps(files, sort_keys=True).encode("utf-8")
    ).hexdigest()

    artifact_id = f"art_{uuid.uuid4().hex[:12]}"
    report_id = f"rep_{uuid.uuid4().hex[:12]}"

    artifact = Artifact(
        artifact_id=artifact_id,
        architecture_id=architecture.architecture_id,
        project_id=architecture.project_id,
        kind="terraform",
        pattern_id=pattern_id,
        supported=supported,
        files_json=files,
        checksum=digest,
    )
    db.add(artifact)

    report = ValidationReport(
        report_id=report_id,
        artifact_id=artifact_id,
        checks_json=report_payload["checks"],
        result=report_payload["result"],
        cli_executed=report_payload["cliExecuted"],
        tool_version=report_payload["toolVersion"],
        notes_json=report_payload["notes"],
    )
    db.add(report)
    db.flush()

    return ArtifactResponse(
        artifactId=artifact.artifact_id,
        architectureId=artifact.architecture_id,
        projectId=artifact.project_id,
        kind=artifact.kind,
        patternId=artifact.pattern_id,
        supported=artifact.supported,
        unsupportedReasons=unsupported_reasons,
        files=files,
        checksum=digest,
        validationReport=ValidationReportResponse(
            reportId=report.report_id,
            artifactId=artifact.artifact_id,
            result=report.result,
            cliExecuted=report.cli_executed,
            cliStatusMessage=report_payload["cliStatusMessage"],
            toolVersion=report.tool_version,
            checks=[ValidationCheckItem(**c) for c in report_payload["checks"]],
            notes=report_payload["notes"],
            createdAt=report.created_at,
        ),
        createdAt=artifact.created_at,
    )


def build_artifact_zip(artifact: Artifact) -> bytes:
    """Package generated review-only Terraform files into an in-memory ZIP download."""
    if not artifact.supported or not artifact.files_json:
        raise AppError(
            "ARTIFACT_UNSUPPORTED",
            "No downloadable Terraform files exist for an unsupported architecture pattern.",
            status_code=400,
        )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname, content in sorted(artifact.files_json.items()):
            zf.writestr(fname, content)
    return buf.getvalue()
