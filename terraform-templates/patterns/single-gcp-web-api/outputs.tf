output "cloud_run_uri" {
  description = "HTTPS endpoint URI for Cloud Run service"
  value       = google_cloud_run_v2_service.api.uri
}

output "gcs_bucket_name" {
  description = "Uniform-access Cloud Storage bucket name"
  value       = google_storage_bucket.assets.name
}
