variable "aws_region" {
  description = "Region for the provider. Budgets and Cost Explorer are global; us-east-1 is the conventional home."
  type        = string
  default     = "us-east-1"
}

variable "project" {
  description = "Name prefix for budget and anomaly resources."
  type        = string
  default     = "moneysaver"
}

variable "monthly_budget_usd" {
  description = "Monthly cost budget in USD. Alerts fire at 80% actual, 100% actual, 100% forecast."
  type        = number
  default     = 100
}

variable "anomaly_threshold_usd" {
  description = "Daily anomaly impact (USD) that triggers an email."
  type        = number
  default     = 10
}

variable "alert_email" {
  description = "Email that receives budget and anomaly alerts."
  type        = string
}
