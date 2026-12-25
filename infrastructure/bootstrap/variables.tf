variable "aws_region" {
  description = "AWS region for Terraform state resources."
  type        = string
  default     = "eu-west-1"

  validation {
    condition     = var.aws_region == "eu-west-1"
    error_message = "The ADMOSA baseline pins the AWS region to eu-west-1."
  }
}

variable "project_name" {
  description = "Project tag value."
  type        = string
  default     = "admosa"
}

variable "state_bucket_name" {
  description = "Globally unique S3 bucket for Terraform remote state."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$", var.state_bucket_name))
    error_message = "state_bucket_name must be a valid lowercase S3 bucket name."
  }
}

variable "lock_table_name" {
  description = "DynamoDB table name for Terraform state locking."
  type        = string
  default     = "admosa-terraform-locks"
}
