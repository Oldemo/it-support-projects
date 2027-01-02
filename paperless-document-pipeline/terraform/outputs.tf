output "incoming_bucket" {
  description = "Upload scanned documents here to trigger processing"
  value       = aws_s3_bucket.incoming.bucket
}

output "processed_bucket" {
  description = "Auto-filed documents land here, by category prefix"
  value       = aws_s3_bucket.processed.bucket
}

output "quarantine_bucket" {
  description = "Sensitive, duplicate, and unrecognised documents wait here for a human"
  value       = aws_s3_bucket.quarantine.bucket
}

output "metadata_table" {
  description = "DynamoDB table holding classification metadata per document"
  value       = aws_dynamodb_table.documents.name
}

output "processor_function" {
  description = "Lambda function that classifies and routes documents"
  value       = aws_lambda_function.processor.function_name
}
