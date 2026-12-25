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
  type = string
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
