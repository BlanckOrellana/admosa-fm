output "public_url" {
  description = "Public HTTPS URL once DNS points at the Elastic IP and Caddy obtains a certificate."
  value       = "https://${module.compute.public_domain}"
}

output "public_domain" {
  description = "Effective public hostname used by Caddy and Django."
  value       = module.compute.public_domain
}

output "instance_id" {
  description = "EC2 instance ID for SSM Run Command."
  value       = module.compute.instance_id
}

output "public_ip" {
  description = "Elastic IP address for the DNS record."
  value       = module.compute.public_ip
}

output "public_dns" {
  description = "Public DNS name associated with the Elastic IP."
  value       = module.compute.public_dns
}

output "ami_id" {
  description = "Ubuntu AMI actually used."
  value       = module.compute.ami_id
}

output "ecr_repository_url" {
  description = "ECR repository used for immutable commit-SHA images."
  value       = module.identity.ecr_repository_url
}

output "github_deploy_role_arn" {
  description = "AWS role assumed by the main-branch GitHub Actions deployment job."
  value       = module.identity.github_deploy_role_arn
}

output "github_oidc_provider_arn" {
  description = "GitHub OIDC provider used by the deployment role."
  value       = module.identity.github_oidc_provider_arn
}

output "files_bucket_name" {
  description = "Private S3 bucket for files, deployment assets, and backups."
  value       = module.storage.bucket_name
}

output "files_bucket_arn" {
  description = "ARN of the private files bucket."
  value       = module.storage.bucket_arn
}

output "ssm_parameter_prefix" {
  description = "Prefix for the four runtime SecureString parameters that must be created before deployment."
  value       = var.ssm_parameter_prefix
}

output "web_log_group_name" {
  description = "CloudWatch log group for Gunicorn/Django JSON logs."
  value       = module.monitoring.web_log_group_name
}

output "proxy_log_group_name" {
  description = "CloudWatch log group for Caddy JSON logs."
  value       = module.monitoring.proxy_log_group_name
}

output "host_log_group_name" {
  description = "CloudWatch log group for host bootstrap and backup logs."
  value       = module.monitoring.host_log_group_name
}

output "cloudwatch_alarm_names" {
  description = "CloudWatch alarms created by the monitoring module."
  value = [
    module.monitoring.instance_status_alarm_name,
    module.monitoring.cpu_alarm_name,
    module.monitoring.disk_alarm_name,
    module.monitoring.memory_alarm_name,
  ]
}
