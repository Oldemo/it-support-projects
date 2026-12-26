variable "aws_region" {
  description = "Region for the provider. IAM itself is global; this only sets the default region."
  type        = string
  default     = "us-east-1"
}

variable "reports_bucket_name" {
  description = "Existing S3 bucket the report-reader role may read reports/ from. Placeholder is replaced into the policy at apply time."
  type        = string
  default     = "example-reports-bucket"
}

variable "create_lab_users" {
  description = "Create two named lab users (no login profile, no access keys) to demonstrate group membership. Off by default."
  type        = bool
  default     = false
}

variable "name_prefix" {
  description = "Prefix for IAM names so the lab is easy to find and destroy."
  type        = string
  default     = "lab"
}
