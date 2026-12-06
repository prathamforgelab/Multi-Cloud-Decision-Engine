output "apprunner_service_url" {
  description = "Placeholder HTTPS service URL after review and manual deployment"
  value       = aws_apprunner_service.api.service_url
}

output "object_bucket_name" {
  description = "Private object storage bucket identifier"
  value       = aws_s3_bucket.object_store.bucket
}
