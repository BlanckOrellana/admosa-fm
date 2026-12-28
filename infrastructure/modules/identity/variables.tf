variable "project_name" {
  type = string
}

variable "environment" {
  type = string
}

variable "aws_region" {
  type = string
}

variable "bucket_name" {
  type = string
}

variable "ssm_parameter_prefix" {
  description = "SSM Parameter Store prefix holding runtime SecureString secrets."
  type        = string
}

variable "web_log_group_name" {
  type = string
}

variable "proxy_log_group_name" {
  type = string
}

variable "host_log_group_name" {
  description = "CloudWatch log group for host bootstrap and backup logs."
  type        = string
}

variable "metric_namespace" {
  description = "CloudWatch namespace for agent-published resource metrics."
  type        = string
}

variable "github_repository" {
  description = "GitHub owner/repository allowed to assume the deployment role."
  type        = string
}

variable "github_owner_id" {
  description = "Immutable numeric GitHub owner ID used in the OIDC subject claim."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+$", var.github_owner_id))
    error_message = "github_owner_id must be a numeric GitHub user or organization ID."
  }
}

variable "github_repository_id" {
  description = "Immutable numeric GitHub repository ID used in the OIDC subject claim."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+$", var.github_repository_id))
    error_message = "github_repository_id must be a numeric GitHub repository ID."
  }
}

variable "github_oidc_provider_arn" {
  description = "Existing GitHub OIDC provider ARN, or null to create one."
  type        = string
  default     = null
}
