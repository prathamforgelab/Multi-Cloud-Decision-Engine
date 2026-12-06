variable "project_slug" {
  description = "Validated lowercase identifier for demo resource naming"
  type        = string
  default     = "sample-api-demo"
}

variable "gcp_project_id" {
  description = "Target Google Cloud project ID (placeholder for review)"
  type        = string
  default     = "replace-with-gcp-project-id"
}

variable "gcp_region" {
  description = "Allowlisted GCP region"
  type        = string
  default     = "asia-south1"
}
