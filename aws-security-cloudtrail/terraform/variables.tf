variable "aws_region" {
  description = "Home region for the trail, log group, and alarms. The trail still records every region."
  type        = string
  default     = "us-east-1"
}

variable "name_prefix" {
  description = "Prefix for resource names, e.g. support-lab."
  type        = string
  default     = "support-lab"
}

variable "alert_email" {
  description = "Optional email for SNS security alerts. Leave empty to skip the subscription (confirm the email AWS sends, or alerts go nowhere)."
  type        = string
  default     = ""
}

variable "log_retention_days" {
  description = "How long CloudWatch Logs keeps trail events for fast searching."
  type        = number
  default     = 30
}

variable "s3_expiration_days" {
  description = "How long the S3 archive keeps trail log files before expiring them."
  type        = number
  default     = 365
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default = {
    Project   = "aws-security-cloudtrail"
    ManagedBy = "terraform"
    Purpose   = "lab"
  }
}
