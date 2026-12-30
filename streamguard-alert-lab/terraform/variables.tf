variable "aws_region" {
  description = "AWS region for the monitored instance and alarms"
  type        = string
  default     = "us-east-1"
}

variable "project" {
  description = "Name prefix for alarms, log group, and dashboard"
  type        = string
  default     = "streamguard-lab"
}

variable "instance_id" {
  description = "EC2 instance ID to monitor (CPU + status check alarms)"
  type        = string
}

variable "alert_email" {
  description = "Optional email subscribed to the SNS alert topic (confirmation email must be accepted)"
  type        = string
  default     = ""
}

variable "cpu_critical_percent" {
  description = "CPU threshold that pages after 3 consecutive 5-minute periods"
  type        = number
  default     = 90
}

variable "error_burst_threshold" {
  description = "ERROR log lines in 5 minutes that count as a burst"
  type        = number
  default     = 20
}

variable "heartbeat_periods" {
  description = "Consecutive 5-minute periods with no HEARTBEAT before alarming"
  type        = number
  default     = 3
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention for the app log group"
  type        = number
  default     = 30
}
