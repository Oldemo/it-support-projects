terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

data "aws_caller_identity" "current" {}

locals {
  policy_dir = "${path.module}/../policies"
  # The standalone JSON files are the source of truth. Two placeholders are
  # substituted at apply time so the repo never contains a real account ID
  # or bucket name.
  report_reader_policy = replace(
    file("${local.policy_dir}/report-reader.json"),
    "REPLACE_WITH_REPORTS_BUCKET", var.reports_bucket_name
  )
  assume_operator_policy = replace(
    file("${local.policy_dir}/assume-support-operator.json"),
    "REPLACE_WITH_ACCOUNT_ID", data.aws_caller_identity.current.account_id
  )
}

# ---------------------------------------------------------------------------
# Policies (loaded from ../policies/*.json — review them there)
# ---------------------------------------------------------------------------

resource "aws_iam_policy" "helpdesk_readonly" {
  name        = "${var.name_prefix}-helpdesk-readonly"
  description = "Read-only diagnostics for Tier 1 support."
  policy      = file("${local.policy_dir}/helpdesk-readonly.json")
}

resource "aws_iam_policy" "require_mfa" {
  name        = "${var.name_prefix}-require-mfa"
  description = "Deny everything except MFA self-service when the session has no MFA."
  policy      = file("${local.policy_dir}/require-mfa.json")
}

resource "aws_iam_policy" "support_operator" {
  name        = "${var.name_prefix}-support-operator"
  description = "Start/stop/reboot only EC2 instances tagged SupportManaged=true."
  policy      = file("${local.policy_dir}/support-operator.json")
}

resource "aws_iam_policy" "report_reader" {
  name        = "${var.name_prefix}-report-reader"
  description = "Read objects under reports/ in one bucket. Nothing else."
  policy      = local.report_reader_policy
}

resource "aws_iam_policy" "assume_support_operator" {
  name        = "${var.name_prefix}-assume-support-operator"
  description = "Allow assuming the support-operator role, MFA session required."
  policy      = local.assume_operator_policy
}

# ---------------------------------------------------------------------------
# Groups: people get access through membership, never direct policy edits
# ---------------------------------------------------------------------------

resource "aws_iam_group" "helpdesk_readonly" {
  name = "${var.name_prefix}-helpdesk-readonly"
}

resource "aws_iam_group" "helpdesk_operators" {
  name = "${var.name_prefix}-helpdesk-operators"
}

resource "aws_iam_group_policy_attachment" "readonly_diagnostics" {
  group      = aws_iam_group.helpdesk_readonly.name
  policy_arn = aws_iam_policy.helpdesk_readonly.arn
}

resource "aws_iam_group_policy_attachment" "readonly_mfa_gate" {
  group      = aws_iam_group.helpdesk_readonly.name
  policy_arn = aws_iam_policy.require_mfa.arn
}

resource "aws_iam_group_policy_attachment" "operators_mfa_gate" {
  group      = aws_iam_group.helpdesk_operators.name
  policy_arn = aws_iam_policy.require_mfa.arn
}

resource "aws_iam_group_policy_attachment" "operators_assume_role" {
  group      = aws_iam_group.helpdesk_operators.name
  policy_arn = aws_iam_policy.assume_support_operator.arn
}

# ---------------------------------------------------------------------------
# Roles: temporary credentials, assumed deliberately (people) or
# automatically (workloads). Neither role has a password or access key.
# ---------------------------------------------------------------------------

# Elevation role for support staff. Trust policy: same account, MFA required.
resource "aws_iam_role" "support_operator" {
  name                 = "support-operator"
  description          = "One-hour elevation for tagged-instance start/stop. MFA required to assume."
  max_session_duration = 3600

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid    = "AccountUsersWithMfaOnly"
      Effect = "Allow"
      Principal = {
        AWS = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:root"
      }
      Action = "sts:AssumeRole"
      Condition = {
        Bool = { "aws:MultiFactorAuthPresent" = "true" }
      }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "support_operator" {
  role       = aws_iam_role.support_operator.name
  policy_arn = aws_iam_policy.support_operator.arn
}

# Workload role for an EC2 instance that reads reports. No keys on disk:
# the instance metadata service hands out short-lived credentials.
resource "aws_iam_role" "report_reader" {
  name        = "report-reader"
  description = "EC2 workload role: read reports/ prefix of one bucket."

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "Ec2ServiceOnly"
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "report_reader" {
  role       = aws_iam_role.report_reader.name
  policy_arn = aws_iam_policy.report_reader.arn
}

resource "aws_iam_instance_profile" "report_reader" {
  name = "report-reader"
  role = aws_iam_role.report_reader.name
}

# ---------------------------------------------------------------------------
# Optional lab users: membership demo only. No login profile, no access
# keys — credentials are deliberately out of scope for this lab.
# ---------------------------------------------------------------------------

resource "aws_iam_user" "lab" {
  for_each = var.create_lab_users ? toset(["lab-helpdesk-reader", "lab-helpdesk-operator"]) : toset([])
  name     = each.value
}

resource "aws_iam_user_group_membership" "reader" {
  count  = var.create_lab_users ? 1 : 0
  user   = aws_iam_user.lab["lab-helpdesk-reader"].name
  groups = [aws_iam_group.helpdesk_readonly.name]
}

resource "aws_iam_user_group_membership" "operator" {
  count  = var.create_lab_users ? 1 : 0
  user   = aws_iam_user.lab["lab-helpdesk-operator"].name
  groups = [aws_iam_group.helpdesk_readonly.name, aws_iam_group.helpdesk_operators.name]
}
