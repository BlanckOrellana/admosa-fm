variable "aws_region" {
  description = "AWS region; ADMOSA pins us-east-2."
  type        = string
  default     = "us-east-2"

  validation {
    condition     = var.aws_region == "us-east-2"
    error_message = "The architecture baseline pins the AWS region to us-east-2."
  }
}

variable "project_name" {
  description = "Short lowercase project name used in resource names and tags."
  type        = string
  default     = "admosa"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,20}$", var.project_name))
    error_message = "project_name must be short lowercase letters, digits, and hyphens."
  }
}

variable "environment" {
  description = "Environment name."
  type        = string
  default     = "demo"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,12}$", var.environment))
    error_message = "environment must be short lowercase letters, digits, and hyphens."
  }
}

variable "domain" {
  description = "Public DNS hostname for Caddy HTTPS (without scheme). Required unless use_sslip_domain is true."
  type        = string
  default     = null

  validation {
    condition     = var.domain == null || can(regex("^[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$", var.domain))
    error_message = "domain must be a hostname without scheme, path, or spaces."
  }
}

variable "use_sslip_domain" {
  description = "Derive the public hostname from the Elastic IP using sslip.io instead of supplying domain."
  type        = bool
  default     = false
}

variable "bucket_name" {
  description = "Globally unique private S3 bucket name for files, backups, and deployment assets."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$", var.bucket_name))
    error_message = "bucket_name must be a valid lowercase S3 bucket name."
  }
}

variable "github_repository" {
  description = "GitHub owner/repository allowed to deploy through OIDC."
  type        = string

  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repository))
    error_message = "github_repository must be in owner/repository form."
  }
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
  description = "Existing GitHub OIDC provider ARN in this account, or null to create one."
  type        = string
  default     = null
}

variable "instance_type" {
  description = "EC2 instance type sized for Django, PostgreSQL, and Caddy."
  type        = string
  default     = "t3.small"

  validation {
    condition     = can(regex("^[a-z0-9]+\\.[a-z0-9]+$", var.instance_type))
    error_message = "instance_type must be an EC2 instance type such as t3.small."
  }
}

variable "ami_id" {
  description = "Optional explicit Ubuntu 24.04 AMI ID; null selects the latest Canonical image."
  type        = string
  default     = null
}

variable "ssm_parameter_prefix" {
  description = "SSM Parameter Store prefix for runtime SecureString secrets (no trailing slash)."
  type        = string
  default     = "/admosa/demo"

  validation {
    condition     = can(regex("^/[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*$", var.ssm_parameter_prefix))
    error_message = "ssm_parameter_prefix must start with / and have no trailing slash."
  }
}

variable "alarm_actions" {
  description = "Optional SNS topic ARNs for CloudWatch alarm and recovery notifications."
  type        = list(string)
  default     = []
}
