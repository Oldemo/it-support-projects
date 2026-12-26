output "helpdesk_readonly_group" {
  description = "Group carrying read-only diagnostics + MFA gate."
  value       = aws_iam_group.helpdesk_readonly.name
}

output "helpdesk_operators_group" {
  description = "Group allowed to assume the support-operator role (MFA required)."
  value       = aws_iam_group.helpdesk_operators.name
}

output "support_operator_role_arn" {
  description = "ARN to pass to: aws sts assume-role --role-arn <this> --role-session-name support --serial-number <mfa-arn> --token-code <code>"
  value       = aws_iam_role.support_operator.arn
}

output "report_reader_instance_profile" {
  description = "Attach this instance profile to an EC2 instance to demo keyless S3 reads."
  value       = aws_iam_instance_profile.report_reader.name
}
