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

variable "github_oidc_provider_arn" {
  description = "Existing GitHub OIDC provider ARN, or null to create one."
  type        = string
  default     = null
}
