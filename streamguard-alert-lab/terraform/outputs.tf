output "alert_topic_arn" {
  description = "SNS topic all StreamGuard alarms notify"
  value       = aws_sns_topic.alerts.arn
}

output "log_group_name" {
  description = "Log group the app should ship logs to (ERROR and HEARTBEAT lines are filtered)"
  value       = aws_cloudwatch_log_group.app.name
}

output "composite_alarm_name" {
  description = "Single alarm that fires when any StreamGuard alarm fires"
  value       = aws_cloudwatch_composite_alarm.service_unhealthy.alarm_name
}

output "dashboard_name" {
  description = "CloudWatch dashboard with CPU, error/heartbeat, and alarm widgets"
  value       = aws_cloudwatch_dashboard.streamguard.dashboard_name
}
