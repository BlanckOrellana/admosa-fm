variable "name_prefix" {
  type = string
}

variable "project_tag" {
  type = string
}

variable "environment" {
  type = string
}

variable "aws_region" {
  type = string
}

variable "instance_type" {
  type    = string
  default = "t3.small"
}

variable "ami_id" {
  description = "Optional explicit Ubuntu 24.04 AMI ID; otherwise the latest Canonical image is selected."
  type        = string
  default     = null
}

variable "subnet_id" {
  type = string
}

variable "security_group_id" {
  type = string
}

variable "instance_profile_name" {
  type = string
}

variable "bucket_name" {
  type = string
}

variable "deploy_prefix" {
  type = string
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

variable "ssm_parameter_prefix" {
  type = string
}

variable "web_log_group_name" {
  type = string
}

variable "proxy_log_group_name" {
  type = string
}

variable "host_log_group_name" {
  type = string
}

variable "metric_namespace" {
  type = string
}
