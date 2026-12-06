# Allowlisted Terraform Template Subset (Review Only)

This directory documents the four allowlisted infrastructure template patterns rendered by `backend/app/services/terraform.py`:

1. `single-aws-web-api` — AWS App Runner + RDS PostgreSQL + S3 + IAM/Secrets Manager + CloudWatch
2. `single-azure-web-api` — Azure Container Apps + PostgreSQL Flexible Server + Blob Storage + User-Assigned Identity + Log Analytics
3. `single-gcp-web-api` — Google Cloud Run v2 + Cloud SQL PostgreSQL + Cloud Storage + Secret Manager + Service Account
4. `hybrid-aws-gcp-web-api` — Google Cloud Run v2 compute + AWS RDS PostgreSQL & S3 persistence

> **Safety Notice:** Review-only templates. Never concatenate arbitrary user HCL, never embed cloud credentials, and never run `terraform plan` or `terraform apply` from the web application.
