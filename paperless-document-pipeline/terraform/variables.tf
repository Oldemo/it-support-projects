variable "aws_region" {
  description = "AWS region for the document pipeline"
  type        = string
  default     = "us-east-1"
}

variable "project" {
  description = "Name prefix for all resources"
  type        = string
  default     = "paperless-lab"
}

variable "alert_email" {
  description = "Email for pipeline failure alerts (SNS subscription must be confirmed)"
  type        = string
}

variable "quarantine_retention_days" {
  description = "Days quarantined documents are kept before lifecycle expiry"
  type        = number
  default     = 365
}
