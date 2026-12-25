output "state_bucket_name" {
  description = "Bucket to configure in the demo environment backend."
  value       = aws_s3_bucket.state.bucket
}

output "state_bucket_arn" {
  description = "ARN of the remote state bucket."
  value       = aws_s3_bucket.state.arn
}

output "lock_table_name" {
  description = "DynamoDB lock table to configure in the demo environment backend."
  value       = aws_dynamodb_table.lock.name
}

output "aws_region" {
  description = "Region for the remote backend."
  value       = var.aws_region
}
