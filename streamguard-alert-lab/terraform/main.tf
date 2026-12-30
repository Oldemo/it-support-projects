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

# StreamGuard on AWS: the same three alert ideas as scripts/streamguard.py,
# expressed with native CloudWatch primitives.
#   threshold  -> metric alarms (CPU, status check)
#   rate       -> log metric filter + alarm (application error burst)
#   heartbeat  -> alarm on missing data (treat_missing_data = "breaching")
# SNS is the single notification path so there is one place to add
# email / SMS / a ticketing webhook later.

resource "aws_sns_topic" "alerts" {
  name = "${var.project}-alerts"
}

resource "aws_sns_topic_subscription" "email" {
  count     = var.alert_email == "" ? 0 : 1
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

resource "aws_cloudwatch_log_group" "app" {
  name              = "/streamguard/${var.project}"
  retention_in_days = var.log_retention_days
}

# --- threshold: sustained high CPU on the app instance -------------------
resource "aws_cloudwatch_metric_alarm" "cpu_high" {
  alarm_name          = "${var.project}-cpu-high"
  alarm_description   = "CPU above ${var.cpu_critical_percent}% for 3 consecutive 5-minute periods"
  namespace           = "AWS/EC2"
  metric_name         = "CPUUtilization"
  statistic           = "Average"
  period              = 300
  evaluation_periods  = 3
  threshold           = var.cpu_critical_percent
  comparison_operator = "GreaterThanOrEqualToThreshold"
  # Missing CPU data usually means the instance/agent is gone, not healthy.
  treat_missing_data = "breaching"

  dimensions = {
    InstanceId = var.instance_id
  }

  alarm_actions = [aws_sns_topic.alerts.arn]
  ok_actions    = [aws_sns_topic.alerts.arn]
}

# --- threshold: EC2 status check (host or instance impairment) ----------
resource "aws_cloudwatch_metric_alarm" "status_check" {
  alarm_name          = "${var.project}-status-check-failed"
  alarm_description   = "EC2 status check failing: instance unreachable or impaired"
  namespace           = "AWS/EC2"
  metric_name         = "StatusCheckFailed"
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 2
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "breaching"

  dimensions = {
    InstanceId = var.instance_id
  }

  alarm_actions = [aws_sns_topic.alerts.arn]
  ok_actions    = [aws_sns_topic.alerts.arn]
}

# --- rate: application error burst from the log stream ------------------
resource "aws_cloudwatch_log_metric_filter" "app_errors" {
  name           = "${var.project}-app-errors"
  log_group_name = aws_cloudwatch_log_group.app.name
  pattern        = "ERROR"

  metric_transformation {
    name          = "AppErrorCount"
    namespace     = "StreamGuard/${var.project}"
    value         = "1"
    default_value = "0"
  }
}

resource "aws_cloudwatch_metric_alarm" "error_burst" {
  alarm_name          = "${var.project}-error-burst"
  alarm_description   = "More than ${var.error_burst_threshold} ERROR log lines in 5 minutes"
  namespace           = "StreamGuard/${var.project}"
  metric_name         = "AppErrorCount"
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = var.error_burst_threshold
  comparison_operator = "GreaterThanThreshold"
  # No log lines at all is the heartbeat alarm's job, not this one's.
  treat_missing_data = "notBreaching"

  alarm_actions = [aws_sns_topic.alerts.arn]
  ok_actions    = [aws_sns_topic.alerts.arn]
}

# --- heartbeat: the app must keep logging; silence is a signal ----------
resource "aws_cloudwatch_log_metric_filter" "heartbeat" {
  name           = "${var.project}-heartbeat"
  log_group_name = aws_cloudwatch_log_group.app.name
  pattern        = "HEARTBEAT"

  metric_transformation {
    name          = "HeartbeatCount"
    namespace     = "StreamGuard/${var.project}"
    value         = "1"
    default_value = "0"
  }
}

resource "aws_cloudwatch_metric_alarm" "heartbeat_missing" {
  alarm_name          = "${var.project}-heartbeat-missing"
  alarm_description   = "No HEARTBEAT log line for ${var.heartbeat_periods * 5} minutes: app or agent may be down"
  namespace           = "StreamGuard/${var.project}"
  metric_name         = "HeartbeatCount"
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = var.heartbeat_periods
  threshold           = 1
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"

  alarm_actions = [aws_sns_topic.alerts.arn]
  ok_actions    = [aws_sns_topic.alerts.arn]
}

# --- one composite alarm so on-call gets a single "service unhealthy" ---
resource "aws_cloudwatch_composite_alarm" "service_unhealthy" {
  alarm_name        = "${var.project}-service-unhealthy"
  alarm_description = "Any StreamGuard alarm is firing"
  alarm_rule = join(" OR ", [
    "ALARM(${aws_cloudwatch_metric_alarm.cpu_high.alarm_name})",
    "ALARM(${aws_cloudwatch_metric_alarm.status_check.alarm_name})",
    "ALARM(${aws_cloudwatch_metric_alarm.error_burst.alarm_name})",
    "ALARM(${aws_cloudwatch_metric_alarm.heartbeat_missing.alarm_name})",
  ])

  alarm_actions = [aws_sns_topic.alerts.arn]
  ok_actions    = [aws_sns_topic.alerts.arn]
}

resource "aws_cloudwatch_dashboard" "streamguard" {
  dashboard_name = "${var.project}-streamguard"
  dashboard_body = jsonencode({
    widgets = [
      {
        type   = "metric"
        x      = 0
        y      = 0
        width  = 12
        height = 6
        properties = {
          title   = "EC2 CPU %"
          region  = var.aws_region
          view    = "timeSeries"
          metrics = [["AWS/EC2", "CPUUtilization", "InstanceId", var.instance_id]]
        }
      },
      {
        type   = "metric"
        x      = 12
        y      = 0
        width  = 12
        height = 6
        properties = {
          title  = "App errors / heartbeat (5 min)"
          region = var.aws_region
          view   = "timeSeries"
          metrics = [
            ["StreamGuard/${var.project}", "AppErrorCount", { stat = "Sum" }],
            ["StreamGuard/${var.project}", "HeartbeatCount", { stat = "Sum" }],
          ]
        }
      },
      {
        type   = "alarm"
        x      = 0
        y      = 6
        width  = 24
        height = 4
        properties = {
          title = "StreamGuard alarms"
          alarms = [
            aws_cloudwatch_composite_alarm.service_unhealthy.arn,
            aws_cloudwatch_metric_alarm.cpu_high.arn,
            aws_cloudwatch_metric_alarm.status_check.arn,
            aws_cloudwatch_metric_alarm.error_burst.arn,
            aws_cloudwatch_metric_alarm.heartbeat_missing.arn,
          ]
        }
      },
    ]
  })
}
