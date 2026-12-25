output "app_url" {
  description = "Public URL of the notes app (Elastic IP)"
  value       = "http://${aws_eip.app.public_ip}"
}

output "health_check_url" {
  description = "Health endpoint that also verifies database reachability"
  value       = "http://${aws_eip.app.public_ip}/health"
}

output "rds_endpoint" {
  description = "RDS endpoint (private; must NOT be reachable from your laptop)"
  value       = aws_db_instance.notes.address
}

output "db_secret_name" {
  description = "Secrets Manager secret the app reads at startup"
  value       = aws_secretsmanager_secret.db.name
}
