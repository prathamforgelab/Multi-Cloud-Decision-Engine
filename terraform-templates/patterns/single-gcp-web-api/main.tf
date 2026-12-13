# Allowlisted Pattern: single-gcp-web-api (Review only — no deployment)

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
