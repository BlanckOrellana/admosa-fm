variable "bucket_name" {
  description = "Globally unique private S3 bucket name."
  type        = string
}

variable "app_role_arn" {
  description = "EC2 workload role ARN allowed to use the bucket."
  type        = string
}
