variable "project_slug" {
  description = "Validated lowercase identifier for demo resource naming"
  type        = string
  default     = "sample-api-demo"
}

variable "azure_region" {
  description = "Allowlisted Azure region"
  type        = string
  default     = "centralindia"
}

variable "db_storage_mb" {
  description = "PostgreSQL Flexible Server storage in MB"
  type        = number
  default     = 131072
}
