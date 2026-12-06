"""Synthetic demo data, bundled sample repository files, and curated catalogue seed."""

from typing import Any

from sqlalchemy.orm import Session

from app.db.models import Capability, PriceRecord, Provider, Region, Service, User

CATALOGUE_VERSION = "catalogue-demo-v1"
PRICING_EFFECTIVE_DATE = "2026-01-15"
PRICING_ADAPTER_VERSION = "fixture-pricing-v1"
PRICE_DISCLAIMER = (
    "Illustrative demo estimate — not a provider quote. "
    "Values come from synthetic offline fixtures (effective 2026-01-15), not live provider billing."
)

DEMO_PROJECT_SEED: dict[str, Any] = {
    "project": {
        "id": "demo-project-001",
        "name": "Sample REST API Platform",
        "description": (
            "A small REST API with a relational database and object storage. "
            "Repository evidence and pricing are synthetic demo fixtures."
        ),
        "sourceType": "sample",
        "environment": "DEMO",
        "analysisVersion": "static-rules-demo-1.0",
    },
    "workload": {
        "peakRequestsPerSecond": 50,
        "storageGB": 100,
        "monthlyEgressGB": 200,
        "preferredCountry": "IN",
        "preferredRegionLabel": "India region (where supported by fixture)",
        "monthlyBudgetINR": 15000,
        "availabilityPreference": "99.9%",
        "maxProviders": 2,
        "allowedProviders": ["aws", "azure", "gcp"],
        "security": [
            "encryption-at-rest",
            "encryption-in-transit",
            "managed-identity-or-secrets",
        ],
    },
    "weights": {
        "cost": 30,
        "capabilityFit": 25,
        "reliability": 15,
        "securityAlignment": 15,
        "regionalPerformanceFit": 10,
        "operationalSimplicity": 5,
    },
}

# Synthetic sample repository files analyzed deterministically by the static analyzer
# (never executed; demonstrates manifest detection + secret redaction).
SAMPLE_REPO_FILES: dict[str, str] = {
    "package.json": """{
  "name": "sample-rest-api-platform",
  "version": "1.0.0",
  "private": true,
  "dependencies": {
    "express": "^4.19.2",
    "pg": "^8.13.0",
    "@aws-sdk/client-s3": "^3.600.0",
    "helmet": "^8.0.0",
    "jsonwebtoken": "^9.0.2",
    "pino": "^9.4.0"
  }
}
""",
    "src/server.ts": """import express from "express";
import helmet from "helmet";
import pino from "pino";

const app = express();
const logger = pino();
app.use(helmet());
app.get("/health", (_req, res) => res.json({ ok: true }));
export default app;
""",
    "src/db/connection.ts": """import { Pool } from "pg";

// Synthetic demo fixture: secret value below is intentionally redacted during analysis.
const FALLBACK_URL = "postgres://demo_app:SuperSecretDemoPass123@db.internal.local:5432/appdb";

export function createPool() {
  return new Pool({ connectionString: process.env.DATABASE_URL || FALLBACK_URL });
}
""",
    "src/storage/upload.ts": """import { S3Client, PutObjectCommand } from "@aws-sdk/client-s3";

// Upload adapter pattern detected for object/file persistence.
const bucketName = process.env.OBJECT_BUCKET || "demo-uploads";
export const storageClient = new S3Client({ region: "ap-south-1" });
export { PutObjectCommand, bucketName };
""",
    "Dockerfile": """FROM node:22-alpine
WORKDIR /app
COPY package*.json ./
RUN npm ci --omit=dev
COPY . .
EXPOSE 8080
CMD ["node", "dist/server.js"]
""",
    ".env.example": """DATABASE_URL=postgres://user:password@localhost:5432/app
JWT_SECRET=demo-placeholder-key-never-use-in-prod
OBJECT_BUCKET=demo-uploads
""",
}

PROVIDERS_SEED = [
    {"provider_id": "prov_aws", "code": "aws", "name": "Amazon Web Services", "geography": "Global / India"},
    {"provider_id": "prov_azure", "code": "azure", "name": "Microsoft Azure", "geography": "Global / India"},
    {"provider_id": "prov_gcp", "code": "gcp", "name": "Google Cloud", "geography": "Global / India"},
]

REGIONS_SEED = [
    {
        "region_id": "reg_aws_ap_south_1",
        "provider_id": "prov_aws",
        "code": "ap-south-1",
        "display_name": "Asia Pacific (Mumbai)",
        "geography": "IN",
        "is_india_region": True,
    },
    {
        "region_id": "reg_aws_us_east_1",
        "provider_id": "prov_aws",
        "code": "us-east-1",
        "display_name": "US East (N. Virginia)",
        "geography": "US",
        "is_india_region": False,
    },
    {
        "region_id": "reg_azure_centralindia",
        "provider_id": "prov_azure",
        "code": "centralindia",
        "display_name": "Central India (Pune)",
        "geography": "IN",
        "is_india_region": True,
    },
    {
        "region_id": "reg_azure_eastus",
        "provider_id": "prov_azure",
        "code": "eastus",
        "display_name": "East US (Virginia)",
        "geography": "US",
        "is_india_region": False,
    },
    {
        "region_id": "reg_gcp_asia_south1",
        "provider_id": "prov_gcp",
        "code": "asia-south1",
        "display_name": "Asia South 1 (Mumbai)",
        "geography": "IN",
        "is_india_region": True,
    },
    {
        "region_id": "reg_gcp_us_central1",
        "provider_id": "prov_gcp",
        "code": "us-central1",
        "display_name": "US Central 1 (Iowa)",
        "geography": "US",
        "is_india_region": False,
    },
]

SERVICES_SEED: list[dict[str, Any]] = [
    # --- AWS ---
    {
        "service_id": "aws_compute_apprunner",
        "provider_id": "prov_aws",
        "role": "compute",
        "name": "AWS App Runner",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["ap-south-1", "us-east-1"],
            "sla_pct": 99.95,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "autoscaling": True,
            "container_native": True,
            "capability_fit_score": 90.0,
            "ops_simplicity_score": 92.0,
            "security_score": 88.0,
            "regional_perf_in_score": 92.0,
            "regional_perf_us_score": 94.0,
            "summary": "Managed container HTTP API runtime with automatic HTTPS ingress and scaling.",
        },
        "limitations": [
            "Single-container HTTP service focus; complex sidecars require ECS/EKS.",
            "VPC connector required for private RDS access.",
        ],
    },
    {
        "service_id": "aws_compute_ecs_fargate",
        "provider_id": "prov_aws",
        "role": "compute",
        "name": "Amazon ECS on AWS Fargate",
        "supported_for_terraform": False,
        "attributes": {
            "regions": ["ap-south-1", "us-east-1"],
            "sla_pct": 99.99,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "autoscaling": True,
            "container_native": True,
            "capability_fit_score": 94.0,
            "ops_simplicity_score": 72.0,
            "security_score": 92.0,
            "regional_perf_in_score": 92.0,
            "regional_perf_us_score": 95.0,
            "summary": "Serverless container orchestration with fine-grained VPC networking.",
        },
        "limitations": [
            "Excluded from curated Terraform subset v1 (App Runner template is allowlisted instead).",
            "Higher networking and task-definition operational overhead for small APIs.",
        ],
    },
    {
        "service_id": "aws_db_rds_postgres",
        "provider_id": "prov_aws",
        "role": "relational-database",
        "name": "Amazon RDS for PostgreSQL",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["ap-south-1", "us-east-1"],
            "sla_pct": 99.95,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "engine": "PostgreSQL 16",
            "capability_fit_score": 92.0,
            "ops_simplicity_score": 84.0,
            "security_score": 92.0,
            "regional_perf_in_score": 90.0,
            "regional_perf_us_score": 93.0,
            "summary": "Managed PostgreSQL with automated backups, KMS encryption, and Multi-AZ option.",
        },
        "limitations": [
            "Multi-AZ standby roughly doubles compute/storage base cost (not modeled in single-AZ demo fixture).",
        ],
    },
    {
        "service_id": "aws_storage_s3",
        "provider_id": "prov_aws",
        "role": "object-storage",
        "name": "Amazon S3",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["ap-south-1", "us-east-1"],
            "sla_pct": 99.9,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "capability_fit_score": 96.0,
            "ops_simplicity_score": 95.0,
            "security_score": 94.0,
            "regional_perf_in_score": 92.0,
            "regional_perf_us_score": 95.0,
            "summary": "Durable object storage with SSE-S3/KMS encryption and public access block.",
        },
        "limitations": [
            "Outbound internet and cross-cloud egress billed per GB above free tier.",
        ],
    },
    {
        "service_id": "aws_net_apigw_alb",
        "provider_id": "prov_aws",
        "role": "networking-ingress",
        "name": "Amazon API Gateway (HTTP API)",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["ap-south-1", "us-east-1"],
            "sla_pct": 99.95,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "capability_fit_score": 90.0,
            "ops_simplicity_score": 88.0,
            "security_score": 90.0,
            "regional_perf_in_score": 90.0,
            "regional_perf_us_score": 94.0,
            "summary": "Managed TLS ingress, throttling, and HTTP route management.",
        },
        "limitations": [
            "29-second integration timeout limit for synchronous API requests.",
        ],
    },
    {
        "service_id": "aws_iam_secrets",
        "provider_id": "prov_aws",
        "role": "identity-access",
        "name": "AWS IAM & Secrets Manager",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["ap-south-1", "us-east-1"],
            "sla_pct": 99.9,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "cross_cloud_azure_federation": "unknown",
            "capability_fit_score": 92.0,
            "ops_simplicity_score": 82.0,
            "security_score": 94.0,
            "regional_perf_in_score": 90.0,
            "regional_perf_us_score": 92.0,
            "summary": "Least-privilege IAM roles paired with encrypted secret rotation.",
        },
        "limitations": [
            "Cross-cloud secret federation with Azure Key Vault is marked unknown in curated catalogue v1.",
        ],
    },
    {
        "service_id": "aws_obs_cloudwatch",
        "provider_id": "prov_aws",
        "role": "observability",
        "name": "Amazon CloudWatch",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["ap-south-1", "us-east-1"],
            "sla_pct": 99.9,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "capability_fit_score": 86.0,
            "ops_simplicity_score": 88.0,
            "security_score": 88.0,
            "regional_perf_in_score": 88.0,
            "regional_perf_us_score": 90.0,
            "summary": "Centralized logs, metrics, and threshold alarms.",
        },
        "limitations": [
            "High-cardinality custom metrics and trace ingestion can increase cost rapidly.",
        ],
    },
    # --- Azure ---
    {
        "service_id": "azure_compute_aca",
        "provider_id": "prov_azure",
        "role": "compute",
        "name": "Azure Container Apps",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["centralindia", "eastus"],
            "sla_pct": 99.95,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "autoscaling": True,
            "container_native": True,
            "capability_fit_score": 89.0,
            "ops_simplicity_score": 88.0,
            "security_score": 88.0,
            "regional_perf_in_score": 84.0,
            "regional_perf_us_score": 92.0,
            "summary": "Serverless container runtime with built-in HTTP ingress and managed identity.",
        },
        "limitations": [
            "India region in fixture is Central India (Pune), not Mumbai metro.",
        ],
    },
    {
        "service_id": "azure_compute_functions",
        "provider_id": "prov_azure",
        "role": "compute",
        "name": "Azure Functions (Flex Consumption)",
        "supported_for_terraform": False,
        "attributes": {
            "regions": ["centralindia", "eastus"],
            "sla_pct": 99.95,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "autoscaling": True,
            "container_native": False,
            "capability_fit_score": 78.0,
            "ops_simplicity_score": 86.0,
            "security_score": 86.0,
            "regional_perf_in_score": 82.0,
            "regional_perf_us_score": 90.0,
            "summary": "Event/HTTP serverless functions; requires adapting Express monolith handlers.",
        },
        "limitations": [
            "Not in curated Terraform subset v1; containerized Express APIs fit Container Apps better.",
        ],
    },
    {
        "service_id": "azure_db_postgres_flex",
        "provider_id": "prov_azure",
        "role": "relational-database",
        "name": "Azure Database for PostgreSQL Flexible Server",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["centralindia", "eastus"],
            "sla_pct": 99.9,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "engine": "PostgreSQL 16",
            "capability_fit_score": 90.0,
            "ops_simplicity_score": 84.0,
            "security_score": 90.0,
            "regional_perf_in_score": 84.0,
            "regional_perf_us_score": 91.0,
            "summary": "Managed PostgreSQL with Entra ID auth support and burstable/general tiers.",
        },
        "limitations": [
            "99.99% SLA requires zone-redundant HA deployment (not in base demo fixture).",
        ],
    },
    {
        "service_id": "azure_storage_blob",
        "provider_id": "prov_azure",
        "role": "object-storage",
        "name": "Azure Blob Storage",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["centralindia", "eastus"],
            "sla_pct": 99.9,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "capability_fit_score": 92.0,
            "ops_simplicity_score": 90.0,
            "security_score": 90.0,
            "regional_perf_in_score": 85.0,
            "regional_perf_us_score": 92.0,
            "summary": "Hot-tier object storage with HTTPS enforcement and RBAC SAS controls.",
        },
        "limitations": [
            "Requires Azure Storage SDK adapter if app currently imports @aws-sdk/client-s3.",
        ],
    },
    {
        "service_id": "azure_net_appgw",
        "provider_id": "prov_azure",
        "role": "networking-ingress",
        "name": "Azure Application Gateway / ACA Ingress",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["centralindia", "eastus"],
            "sla_pct": 99.95,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "capability_fit_score": 88.0,
            "ops_simplicity_score": 80.0,
            "security_score": 90.0,
            "regional_perf_in_score": 84.0,
            "regional_perf_us_score": 91.0,
            "summary": "Managed Layer-7 TLS termination and optional WAF ingress.",
        },
        "limitations": [
            "Dedicated WAF SKU increases baseline fixed monthly charge.",
        ],
    },
    {
        "service_id": "azure_iam_keyvault",
        "provider_id": "prov_azure",
        "role": "identity-access",
        "name": "Microsoft Entra ID & Key Vault",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["centralindia", "eastus"],
            "sla_pct": 99.9,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "cross_cloud_aws_federation": "unknown",
            "capability_fit_score": 90.0,
            "ops_simplicity_score": 82.0,
            "security_score": 92.0,
            "regional_perf_in_score": 84.0,
            "regional_perf_us_score": 90.0,
            "summary": "Managed identities with RBAC-protected secret storage.",
        },
        "limitations": [
            "Cross-cloud AWS workload secret federation is unverified (unknown) in curated catalogue v1.",
        ],
    },
    {
        "service_id": "azure_obs_monitor",
        "provider_id": "prov_azure",
        "role": "observability",
        "name": "Azure Monitor & Log Analytics",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["centralindia", "eastus"],
            "sla_pct": 99.9,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "capability_fit_score": 85.0,
            "ops_simplicity_score": 84.0,
            "security_score": 86.0,
            "regional_perf_in_score": 84.0,
            "regional_perf_us_score": 89.0,
            "summary": "Log Analytics workspace and container telemetry alerts.",
        },
        "limitations": [
            "Log ingestion pricing depends on daily GB volume assumption.",
        ],
    },
    # --- GCP ---
    {
        "service_id": "gcp_compute_cloudrun",
        "provider_id": "prov_gcp",
        "role": "compute",
        "name": "Google Cloud Run",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["asia-south1", "us-central1"],
            "sla_pct": 99.95,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "autoscaling": True,
            "container_native": True,
            "capability_fit_score": 93.0,
            "ops_simplicity_score": 95.0,
            "security_score": 91.0,
            "regional_perf_in_score": 95.0,
            "regional_perf_us_score": 94.0,
            "summary": "Fully managed container runtime with scale-to-zero and native TLS endpoint.",
        },
        "limitations": [
            "Cold start latency applies if min-instances is set to zero.",
        ],
    },
    {
        "service_id": "gcp_compute_gke_autopilot",
        "provider_id": "prov_gcp",
        "role": "compute",
        "name": "Google Kubernetes Engine (Autopilot)",
        "supported_for_terraform": False,
        "attributes": {
            "regions": ["asia-south1", "us-central1"],
            "sla_pct": 99.95,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "autoscaling": True,
            "container_native": True,
            "capability_fit_score": 92.0,
            "ops_simplicity_score": 70.0,
            "security_score": 92.0,
            "regional_perf_in_score": 93.0,
            "regional_perf_us_score": 94.0,
            "summary": "Managed Kubernetes control plane for multi-service workloads.",
        },
        "limitations": [
            "Excluded from curated Terraform subset v1; Cloud Run is simpler for a single API.",
        ],
    },
    {
        "service_id": "gcp_db_cloudsql_postgres",
        "provider_id": "prov_gcp",
        "role": "relational-database",
        "name": "Cloud SQL for PostgreSQL",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["asia-south1", "us-central1"],
            "sla_pct": 99.95,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "engine": "PostgreSQL 16",
            "capability_fit_score": 91.0,
            "ops_simplicity_score": 86.0,
            "security_score": 91.0,
            "regional_perf_in_score": 93.0,
            "regional_perf_us_score": 93.0,
            "summary": "Managed PostgreSQL with Cloud SQL Auth Proxy and automatic backups.",
        },
        "limitations": [
            "Private IP peering adds VPC connector configuration outside minimal template.",
        ],
    },
    {
        "service_id": "gcp_storage_gcs",
        "provider_id": "prov_gcp",
        "role": "object-storage",
        "name": "Google Cloud Storage",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["asia-south1", "us-central1"],
            "sla_pct": 99.95,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "capability_fit_score": 93.0,
            "ops_simplicity_score": 94.0,
            "security_score": 92.0,
            "regional_perf_in_score": 94.0,
            "regional_perf_us_score": 94.0,
            "summary": "Uniform bucket-level access object store in Mumbai (asia-south1).",
        },
        "limitations": [
            "App uses @aws-sdk/client-s3; migrating to GCS SDK or S3-interop HMAC keys is needed.",
        ],
    },
    {
        "service_id": "gcp_net_clb",
        "provider_id": "prov_gcp",
        "role": "networking-ingress",
        "name": "Cloud Load Balancing (HTTPS)",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["asia-south1", "us-central1"],
            "sla_pct": 99.99,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "capability_fit_score": 92.0,
            "ops_simplicity_score": 86.0,
            "security_score": 92.0,
            "regional_perf_in_score": 94.0,
            "regional_perf_us_score": 95.0,
            "summary": "Global/regional HTTPS load balancing with managed SSL certificates.",
        },
        "limitations": [
            "Dedicated external ALB forwarding rule incurs fixed monthly base fee.",
        ],
    },
    {
        "service_id": "gcp_iam_secrets",
        "provider_id": "prov_gcp",
        "role": "identity-access",
        "name": "Google Cloud IAM & Secret Manager",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["asia-south1", "us-central1"],
            "sla_pct": 99.95,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "workload_identity_aws": True,
            "capability_fit_score": 92.0,
            "ops_simplicity_score": 88.0,
            "security_score": 93.0,
            "regional_perf_in_score": 92.0,
            "regional_perf_us_score": 93.0,
            "summary": "Service-account IAM with Workload Identity Federation support for AWS.",
        },
        "limitations": [
            "Cross-cloud federation requires explicit IAM trust policy review before production use.",
        ],
    },
    {
        "service_id": "gcp_obs_monitoring",
        "provider_id": "prov_gcp",
        "role": "observability",
        "name": "Google Cloud Observability",
        "supported_for_terraform": True,
        "attributes": {
            "regions": ["asia-south1", "us-central1"],
            "sla_pct": 99.9,
            "encryption_in_transit": True,
            "encryption_at_rest": True,
            "managed_identity_or_secrets": True,
            "capability_fit_score": 88.0,
            "ops_simplicity_score": 90.0,
            "security_score": 89.0,
            "regional_perf_in_score": 91.0,
            "regional_perf_us_score": 92.0,
            "summary": "Managed Cloud Logging and Monitoring dashboards for Cloud Run & SQL.",
        },
        "limitations": [
            "Extended log retention beyond 30 days incurs extra GB-month charges.",
        ],
    },
]

# Synthetic INR fixture pricing records per service & region.
# source_url intentionally None because these are offline synthetic fixtures.
PRICE_FIXTURES: list[dict[str, Any]] = [
    # AWS ap-south-1
    ("pr_aws_comp_in", "aws_compute_apprunner", "reg_aws_ap_south_1", "vCPU/memory + RPS scale", "INR/month base+RPS", "base_2100 + rps*28", 2100.0, 28.0),
    ("pr_aws_db_in", "aws_db_rds_postgres", "reg_aws_ap_south_1", "Single-AZ db.t4g.small + SSD", "INR/month + GB", "base_2400 + storage*9.5", 2400.0, 9.5),
    ("pr_aws_s3_in", "aws_storage_s3", "reg_aws_ap_south_1", "Standard storage GB-month", "INR/GB-month", "storage*2.1", 0.0, 2.1),
    ("pr_aws_net_in", "aws_net_apigw_alb", "reg_aws_ap_south_1", "HTTP API + outbound egress", "INR/GB egress", "base_450 + egress*7.8", 450.0, 7.8),
    ("pr_aws_iam_in", "aws_iam_secrets", "reg_aws_ap_south_1", "Secrets Manager 3 slots", "INR/month", "fixed_120", 120.0, 0.0),
    ("pr_aws_obs_in", "aws_obs_cloudwatch", "reg_aws_ap_south_1", "Logs & baseline metrics", "INR/month", "fixed_520", 520.0, 0.0),
    # AWS us-east-1
    ("pr_aws_comp_us", "aws_compute_apprunner", "reg_aws_us_east_1", "vCPU/memory + RPS scale", "INR/month base+RPS", "base_1950 + rps*26", 1950.0, 26.0),
    ("pr_aws_db_us", "aws_db_rds_postgres", "reg_aws_us_east_1", "Single-AZ db.t4g.small + SSD", "INR/month + GB", "base_2250 + storage*9.0", 2250.0, 9.0),
    ("pr_aws_s3_us", "aws_storage_s3", "reg_aws_us_east_1", "Standard storage GB-month", "INR/GB-month", "storage*1.9", 0.0, 1.9),
    ("pr_aws_net_us", "aws_net_apigw_alb", "reg_aws_us_east_1", "HTTP API + outbound egress", "INR/GB egress", "base_420 + egress*7.2", 420.0, 7.2),
    ("pr_aws_iam_us", "aws_iam_secrets", "reg_aws_us_east_1", "Secrets Manager 3 slots", "INR/month", "fixed_110", 110.0, 0.0),
    ("pr_aws_obs_us", "aws_obs_cloudwatch", "reg_aws_us_east_1", "Logs & baseline metrics", "INR/month", "fixed_490", 490.0, 0.0),
    # Azure centralindia
    ("pr_az_comp_in", "azure_compute_aca", "reg_azure_centralindia", "Container Apps vCPU/mem + RPS", "INR/month base+RPS", "base_2250 + rps*30", 2250.0, 30.0),
    ("pr_az_db_in", "azure_db_postgres_flex", "reg_azure_centralindia", "Burstable B1ms/B2s + storage", "INR/month + GB", "base_2550 + storage*10.0", 2550.0, 10.0),
    ("pr_az_blob_in", "azure_storage_blob", "reg_azure_centralindia", "Hot LRS storage GB-month", "INR/GB-month", "storage*1.9", 0.0, 1.9),
    ("pr_az_net_in", "azure_net_appgw", "reg_azure_centralindia", "Ingress + outbound egress", "INR/GB egress", "base_650 + egress*7.4", 650.0, 7.4),
    ("pr_az_iam_in", "azure_iam_keyvault", "reg_azure_centralindia", "Key Vault standard ops", "INR/month", "fixed_95", 95.0, 0.0),
    ("pr_az_obs_in", "azure_obs_monitor", "reg_azure_centralindia", "Log Analytics baseline", "INR/month", "fixed_580", 580.0, 0.0),
    # Azure eastus
    ("pr_az_comp_us", "azure_compute_aca", "reg_azure_eastus", "Container Apps vCPU/mem + RPS", "INR/month base+RPS", "base_2100 + rps*28", 2100.0, 28.0),
    ("pr_az_db_us", "azure_db_postgres_flex", "reg_azure_eastus", "Burstable B1ms/B2s + storage", "INR/month + GB", "base_2350 + storage*9.2", 2350.0, 9.2),
    ("pr_az_blob_us", "azure_storage_blob", "reg_azure_eastus", "Hot LRS storage GB-month", "INR/GB-month", "storage*1.8", 0.0, 1.8),
    ("pr_az_net_us", "azure_net_appgw", "reg_azure_eastus", "Ingress + outbound egress", "INR/GB egress", "base_600 + egress*6.9", 600.0, 6.9),
    ("pr_az_iam_us", "azure_iam_keyvault", "reg_azure_eastus", "Key Vault standard ops", "INR/month", "fixed_90", 90.0, 0.0),
    ("pr_az_obs_us", "azure_obs_monitor", "reg_azure_eastus", "Log Analytics baseline", "INR/month", "fixed_540", 540.0, 0.0),
    # GCP asia-south1
    ("pr_gcp_comp_in", "gcp_compute_cloudrun", "reg_gcp_asia_south1", "Cloud Run vCPU-sec + requests", "INR/month base+RPS", "base_1850 + rps*26", 1850.0, 26.0),
    ("pr_gcp_db_in", "gcp_db_cloudsql_postgres", "reg_gcp_asia_south1", "db-custom-1-3840 + SSD", "INR/month + GB", "base_2350 + storage*9.2", 2350.0, 9.2),
    ("pr_gcp_gcs_in", "gcp_storage_gcs", "reg_gcp_asia_south1", "Standard storage GB-month", "INR/GB-month", "storage*2.0", 0.0, 2.0),
    ("pr_gcp_net_in", "gcp_net_clb", "reg_gcp_asia_south1", "HTTPS LB + internet egress", "INR/GB egress", "base_500 + egress*7.5", 500.0, 7.5),
    ("pr_gcp_iam_in", "gcp_iam_secrets", "reg_gcp_asia_south1", "Secret Manager 3 versions", "INR/month", "fixed_85", 85.0, 0.0),
    ("pr_gcp_obs_in", "gcp_obs_monitoring", "reg_gcp_asia_south1", "Cloud Logging baseline", "INR/month", "fixed_420", 420.0, 0.0),
    # GCP us-central1
    ("pr_gcp_comp_us", "gcp_compute_cloudrun", "reg_gcp_us_central1", "Cloud Run vCPU-sec + requests", "INR/month base+RPS", "base_1700 + rps*24", 1700.0, 24.0),
    ("pr_gcp_db_us", "gcp_db_cloudsql_postgres", "reg_gcp_us_central1", "db-custom-1-3840 + SSD", "INR/month + GB", "base_2180 + storage*8.7", 2180.0, 8.7),
    ("pr_gcp_gcs_us", "gcp_storage_gcs", "reg_gcp_us_central1", "Standard storage GB-month", "INR/GB-month", "storage*1.8", 0.0, 1.8),
    ("pr_gcp_net_us", "gcp_net_clb", "reg_gcp_us_central1", "HTTPS LB + internet egress", "INR/GB egress", "base_470 + egress*6.8", 470.0, 6.8),
    ("pr_gcp_iam_us", "gcp_iam_secrets", "reg_gcp_us_central1", "Secret Manager 3 versions", "INR/month", "fixed_80", 80.0, 0.0),
    ("pr_gcp_obs_us", "gcp_obs_monitoring", "reg_gcp_us_central1", "Cloud Logging baseline", "INR/month", "fixed_390", 390.0, 0.0),
    # Secondary catalog entries: ECS Fargate has an explicit unknown NAT/data-transfer meter to showcase incomplete flag
    ("pr_aws_ecs_in", "aws_compute_ecs_fargate", "reg_aws_ap_south_1", "Fargate vCPU + memory", "INR/month base+RPS", "base_2500 + rps*31", 2500.0, 31.0),
    ("pr_az_fn_in", "azure_compute_functions", "reg_azure_centralindia", "Flex consumption executions", "INR/month base+RPS", "base_1600 + rps*22", 1600.0, 22.0),
    ("pr_gcp_gke_in", "gcp_compute_gke_autopilot", "reg_gcp_asia_south1", "Autopilot pod vCPU + cluster fee", "INR/month base+RPS", "base_3100 + rps*34", 3100.0, 34.0),
]


def seed_reference_catalogue(db: Session) -> None:
    """Idempotently insert the default user, providers, regions, services, and fixture pricing."""
    if db.get(User, "usr_demo_001") is None:
        db.add(
            User(
                user_id="usr_demo_001",
                email="demo@multicloud-engine.local",
                name="PSIT Demo Workspace",
            )
        )

    for prov in PROVIDERS_SEED:
        if db.get(Provider, prov["provider_id"]) is None:
            db.add(Provider(**prov))

    for reg in REGIONS_SEED:
        if db.get(Region, reg["region_id"]) is None:
            db.add(Region(**reg))

    for svc in SERVICES_SEED:
        if db.get(Service, svc["service_id"]) is None:
            db.add(
                Service(
                    service_id=svc["service_id"],
                    provider_id=svc["provider_id"],
                    role=svc["role"],
                    name=svc["name"],
                    attributes_json=svc["attributes"],
                    limitations_json=svc["limitations"],
                    catalogue_version=CATALOGUE_VERSION,
                    supported_for_terraform=svc["supported_for_terraform"],
                )
            )
            db.add(
                Capability(
                    capability_id=f"cap_{svc['service_id']}",
                    service_id=svc["service_id"],
                    role=svc["role"],
                    attributes_json={
                        "sla_pct": svc["attributes"].get("sla_pct"),
                        "encryption_in_transit": svc["attributes"].get("encryption_in_transit"),
                        "encryption_at_rest": svc["attributes"].get("encryption_at_rest"),
                        "managed_identity_or_secrets": svc["attributes"].get("managed_identity_or_secrets"),
                        "regions": svc["attributes"].get("regions", []),
                    },
                )
            )

    for (
        price_id,
        service_id,
        region_id,
        sku_meter,
        unit,
        quantity_formula,
        base_price,
        rate_price,
    ) in PRICE_FIXTURES:
        if db.get(PriceRecord, price_id) is None:
            # Store primary rate or base; formula parameters are kept in tier/model/unit metadata
            unit_val = rate_price if rate_price > 0 else base_price
            db.add(
                PriceRecord(
                    price_id=price_id,
                    service_id=service_id,
                    region_id=region_id,
                    sku_meter=sku_meter,
                    unit=unit,
                    quantity_formula=quantity_formula,
                    unit_price=unit_val,
                    currency="INR",
                    tier=f"base={base_price}|rate={rate_price}",
                    model="synthetic-fixture",
                    effective_date=PRICING_EFFECTIVE_DATE,
                    source_url=None,
                    retrieved_at="2026-01-15T00:00:00Z",
                    adapter_version=PRICING_ADAPTER_VERSION,
                    fixture_flag=True,
                )
            )
