output "budget_name" {
  description = "Monthly budget that sends the 80/100/forecast alerts."
  value       = aws_budgets_budget.monthly.name
}

output "anomaly_monitor_arn" {
  description = "Cost anomaly monitor watching per-service spend."
  value       = aws_ce_anomaly_monitor.services.arn
}
