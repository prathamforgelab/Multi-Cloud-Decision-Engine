output "cloud_run_uri" {
  description = "GCP Cloud Run HTTPS endpoint URI"
  value       = google_cloud_run_v2_service.api.uri
}

output "aws_s3_bucket" {
  description = "AWS S3 bucket identifier"
  value       = aws_s3_bucket.object_store.bucket
}
