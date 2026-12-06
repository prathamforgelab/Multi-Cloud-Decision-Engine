variable "project_slug" {
  description = "Validated lowercase identifier for demo resource naming"
  type        = string
  default     = "sample-api-demo"
}

variable "aws_region" {
  description = "Allowlisted AWS region"
  type        = string
  default     = "ap-south-1"
}

variable "db_allocated_storage_gb" {
  description = "Managed PostgreSQL storage allocation in GB"
  type        = number
  default     = 100
}
