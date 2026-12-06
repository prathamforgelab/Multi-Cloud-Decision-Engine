variable "project_slug" {
  description = "Validated lowercase identifier for demo resource naming"
  type        = string
  default     = "sample-api-demo"
}

variable "aws_region" {
  description = "Allowlisted AWS region for persistence tier"
  type        = string
  default     = "ap-south-1"
}

variable "gcp_region" {
  description = "Allowlisted GCP region for API compute tier"
  type        = string
  default     = "asia-south1"
}

variable "gcp_project_id" {
  description = "Target Google Cloud project ID (placeholder for review)"
  type        = string
  default     = "replace-with-gcp-project-id"
}
