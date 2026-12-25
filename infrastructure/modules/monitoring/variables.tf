variable "project_name" {
  type = string
}

variable "environment" {
  type = string
}

variable "aws_region" {
  type = string
}

variable "instance_id" {
  type = string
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
  type = string
}

variable "alarm_actions" {
  description = "Optional SNS topic ARNs notified by CloudWatch alarms."
  type        = list(string)
  default     = []
}
