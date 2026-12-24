output "instance_public_ip" { value = aws_instance.app.public_ip }
output "documents_bucket" { value = aws_s3_bucket.documents.bucket }
output "records_table" { value = aws_dynamodb_table.records.name }
