terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

data "aws_caller_identity" "current" {}

# ---------------------------------------------------------------------------
# Storage: three buckets, three trust levels.
#   incoming   - scanners/users drop documents here; triggers the Lambda
#   processed  - auto-filed routine documents, one prefix per category
#   quarantine - sensitive / duplicate / unrecognised; human review only
# Keeping quarantine in its own bucket means its access policy can be far
# stricter than the shared processed bucket.
# ---------------------------------------------------------------------------

locals {
  buckets = {
    incoming   = "${var.project}-incoming-${data.aws_caller_identity.current.account_id}"
    processed  = "${var.project}-processed-${data.aws_caller_identity.current.account_id}"
    quarantine = "${var.project}-quarantine-${data.aws_caller_identity.current.account_id}"
  }
}

resource "aws_s3_bucket" "incoming" {
  bucket = local.buckets.incoming
}

resource "aws_s3_bucket" "processed" {
  bucket = local.buckets.processed
}

resource "aws_s3_bucket" "quarantine" {
  bucket = local.buckets.quarantine
}

# Same hardening on every bucket: no public access, versioning on (a bad
# overwrite is recoverable), encryption at rest.
resource "aws_s3_bucket_public_access_block" "all" {
  for_each = {
    incoming   = aws_s3_bucket.incoming.id
    processed  = aws_s3_bucket.processed.id
    quarantine = aws_s3_bucket.quarantine.id
  }
  bucket                  = each.value
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "all" {
  for_each = {
    incoming   = aws_s3_bucket.incoming.id
    processed  = aws_s3_bucket.processed.id
    quarantine = aws_s3_bucket.quarantine.id
  }
  bucket = each.value
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "all" {
  for_each = {
    incoming   = aws_s3_bucket.incoming.id
    processed  = aws_s3_bucket.processed.id
    quarantine = aws_s3_bucket.quarantine.id
  }
  bucket = each.value
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# Quarantined material should not sit forever: expire it after the
# retention window so forgotten sensitive scans age out on their own.
resource "aws_s3_bucket_lifecycle_configuration" "quarantine" {
  bucket = aws_s3_bucket.quarantine.id
  rule {
    id     = "expire-quarantine"
    status = "Enabled"
    filter {}
    expiration {
      days = var.quarantine_retention_days
    }
    noncurrent_version_expiration {
      noncurrent_days = 30
    }
  }
}

# ---------------------------------------------------------------------------
# Metadata: one DynamoDB item per document (category, destination,
# sensitivity, extracted fields) so "where did invoice INV-1042 go?" is a
# query, not a bucket listing.
# ---------------------------------------------------------------------------

resource "aws_dynamodb_table" "documents" {
  name         = "${var.project}-documents"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "document_id"

  attribute {
    name = "document_id"
    type = "S"
  }

  point_in_time_recovery {
    enabled = true
  }

  server_side_encryption {
    enabled = true
  }
}

# ---------------------------------------------------------------------------
# Processor Lambda. Least privilege: read incoming, write processed and
# quarantine, put metadata items, write its own logs. Nothing else.
# ---------------------------------------------------------------------------

data "archive_file" "processor" {
  type        = "zip"
  source_file = "${path.module}/../scripts/document_processor.py"
  output_path = "${path.module}/processor.zip"
}

resource "aws_sqs_queue" "processor_dlq" {
  name                      = "${var.project}-processor-dlq"
  message_retention_seconds = 1209600 # 14 days to investigate failures
}

resource "aws_iam_role" "processor" {
  name = "${var.project}-processor"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "processor" {
  name = "${var.project}-processor"
  role = aws_iam_role.processor.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ReadIncoming"
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = "${aws_s3_bucket.incoming.arn}/*"
      },
      {
        Sid    = "WriteDestinations"
        Effect = "Allow"
        Action = ["s3:PutObject"]
        Resource = [
          "${aws_s3_bucket.processed.arn}/*",
          "${aws_s3_bucket.quarantine.arn}/*",
        ]
      },
      {
        Sid      = "WriteMetadata"
        Effect   = "Allow"
        Action   = ["dynamodb:PutItem"]
        Resource = aws_dynamodb_table.documents.arn
      },
      {
        Sid      = "DeadLetter"
        Effect   = "Allow"
        Action   = ["sqs:SendMessage"]
        Resource = aws_sqs_queue.processor_dlq.arn
      },
    ]
  })
}

resource "aws_cloudwatch_log_group" "processor" {
  name              = "/aws/lambda/${var.project}-processor"
  retention_in_days = 30
}

resource "aws_lambda_function" "processor" {
  function_name    = "${var.project}-processor"
  role             = aws_iam_role.processor.arn
  handler          = "document_processor.lambda_handler"
  runtime          = "python3.12"
  filename         = data.archive_file.processor.output_path
  source_code_hash = data.archive_file.processor.output_base64sha256
  timeout          = 60
  memory_size      = 256

  dead_letter_config {
    target_arn = aws_sqs_queue.processor_dlq.arn
  }

  environment {
    variables = {
      PROCESSED_BUCKET  = aws_s3_bucket.processed.bucket
      QUARANTINE_BUCKET = aws_s3_bucket.quarantine.bucket
      METADATA_TABLE    = aws_dynamodb_table.documents.name
    }
  }

  depends_on = [aws_cloudwatch_log_group.processor]
}

# Basic Lambda logging permissions for the execution role.
resource "aws_iam_role_policy_attachment" "processor_logs" {
  role       = aws_iam_role.processor.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# Upload to incoming/ -> classify and route.
resource "aws_lambda_permission" "incoming" {
  statement_id  = "AllowS3Invoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.processor.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = aws_s3_bucket.incoming.arn
}

resource "aws_s3_bucket_notification" "incoming" {
  bucket = aws_s3_bucket.incoming.id
  lambda_function {
    lambda_function_arn = aws_lambda_function.processor.arn
    events              = ["s3:ObjectCreated:*"]
  }
  depends_on = [aws_lambda_permission.incoming]
}

# ---------------------------------------------------------------------------
# Alerting: if processing starts failing, a human hears about it instead
# of discovering a silent backlog of unfiled documents.
# ---------------------------------------------------------------------------

resource "aws_sns_topic" "alerts" {
  name = "${var.project}-alerts"
}

resource "aws_sns_topic_subscription" "alert_email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

resource "aws_cloudwatch_metric_alarm" "processor_errors" {
  alarm_name          = "${var.project}-processor-errors"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "Errors"
  namespace           = "AWS/Lambda"
  period              = 300
  statistic           = "Sum"
  threshold           = 0
  alarm_description   = "Document processor Lambda is failing; check the DLQ and logs."
  alarm_actions       = [aws_sns_topic.alerts.arn]

  dimensions = {
    FunctionName = aws_lambda_function.processor.function_name
  }
}

resource "aws_cloudwatch_metric_alarm" "dlq_depth" {
  alarm_name          = "${var.project}-dlq-not-empty"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "ApproximateNumberOfMessagesVisible"
  namespace           = "AWS/SQS"
  period              = 300
  statistic           = "Maximum"
  threshold           = 0
  alarm_description   = "Documents failed processing and are waiting in the DLQ."
  alarm_actions       = [aws_sns_topic.alerts.arn]

  dimensions = {
    QueueName = aws_sqs_queue.processor_dlq.name
  }
}
