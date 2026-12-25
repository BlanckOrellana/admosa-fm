output "ec2_role_arn" {
  value = aws_iam_role.ec2.arn
}

output "instance_profile_name" {
  value = aws_iam_instance_profile.ec2.name
}

output "ecr_repository_url" {
  value = aws_ecr_repository.app.repository_url
}

output "ecr_repository_arn" {
  value = aws_ecr_repository.app.arn
}

output "github_deploy_role_arn" {
  value = aws_iam_role.github_deploy.arn
}

output "github_oidc_provider_arn" {
  value = local.github_provider_arn
}
