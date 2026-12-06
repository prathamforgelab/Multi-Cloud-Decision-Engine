# Allowlisted Pattern: hybrid-aws-gcp-web-api (Review only — no deployment)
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
