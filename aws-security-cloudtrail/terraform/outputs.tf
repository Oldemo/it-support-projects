output "trail_arn" {
  description = "ARN of the multi-region CloudTrail trail."
  value       = aws_cloudtrail.main.arn
}

output "log_bucket" {
  description = "S3 bucket holding the encrypted, integrity-validated log archive."
  value       = aws_s3_bucket.trail_logs.bucket
}

output "cloudwatch_log_group" {
  description = "Log group to search for recent events (CloudWatch Logs Insights)."
  value       = aws_cloudwatch_log_group.trail.name
}

output "alert_topic_arn" {
  description = "SNS topic that receives security alarm notifications."
  value       = aws_sns_topic.security_alerts.arn
}

output "alarm_names" {
  description = "CloudWatch alarms watching for root use, MFA-less sign-in, IAM changes, trail tampering, and denied calls."
  value       = [for alarm in aws_cloudwatch_metric_alarm.alerts : alarm.alarm_name]
}
