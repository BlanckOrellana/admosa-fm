variable "name_prefix" {
  description = "Name prefix for networking resources."
  type        = string
}

variable "aws_region" {
  description = "AWS region for the S3 gateway endpoint."
  type        = string
}

variable "vpc_cidr" {
  description = "CIDR block for the VPC."
  type        = string
  default     = "10.20.0.0/16"
}

variable "public_subnet_cidr" {
  description = "CIDR block for the public subnet."
  type        = string
  default     = "10.20.1.0/24"
}

variable "project_tag" {
  description = "Project tag used by SSM resource conditions."
  type        = string
}

variable "environment" {
  description = "Environment name."
  type        = string
}
