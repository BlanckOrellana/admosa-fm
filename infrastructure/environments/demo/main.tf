locals {
  name_prefix          = "${var.project_name}-${var.environment}"
  deploy_prefix        = "deployment"
  web_log_group_name   = "/${var.project_name}/${var.environment}/web"
  proxy_log_group_name = "/${var.project_name}/${var.environment}/proxy"
  host_log_group_name  = "/${var.project_name}/${var.environment}/host"
  metric_namespace     = "ADMOSA/${var.project_name}-${var.environment}"
  repo_root            = "${path.module}/../../.."

  deploy_assets = {
    "compose.yaml"          = "${local.repo_root}/deploy/compose.yaml"
    "compose.aws.yaml"      = "${local.repo_root}/deploy/compose.aws.yaml"
    "Caddyfile"             = "${local.repo_root}/deploy/Caddyfile"
    "scripts/lib.sh"        = "${local.repo_root}/scripts/lib.sh"
    "scripts/compose.sh"    = "${local.repo_root}/scripts/compose.sh"
    "scripts/deploy.sh"     = "${local.repo_root}/scripts/deploy.sh"
    "scripts/rollback.sh"   = "${local.repo_root}/scripts/rollback.sh"
    "scripts/backup-db.sh"  = "${local.repo_root}/scripts/backup-db.sh"
    "scripts/restore-db.sh" = "${local.repo_root}/scripts/restore-db.sh"
  }
}

module "networking" {
  source = "../../modules/networking"

  name_prefix = local.name_prefix
  aws_region  = var.aws_region
  project_tag = var.project_name
  environment = var.environment
}

module "identity" {
  source = "../../modules/identity"

  project_name             = var.project_name
  environment              = var.environment
  aws_region               = var.aws_region
  bucket_name              = var.bucket_name
  ssm_parameter_prefix     = var.ssm_parameter_prefix
  web_log_group_name       = local.web_log_group_name
  proxy_log_group_name     = local.proxy_log_group_name
  host_log_group_name      = local.host_log_group_name
  metric_namespace         = local.metric_namespace
  github_repository        = var.github_repository
  github_owner_id          = var.github_owner_id
  github_repository_id     = var.github_repository_id
  github_oidc_provider_arn = var.github_oidc_provider_arn
}

module "storage" {
  source = "../../modules/storage"

  bucket_name  = var.bucket_name
  app_role_arn = module.identity.ec2_role_arn
}

resource "aws_s3_object" "deploy_assets" {
  for_each = local.deploy_assets

  bucket                 = module.storage.bucket_name
  key                    = "${local.deploy_prefix}/${each.key}"
  source                 = each.value
  etag                   = filemd5(each.value)
  server_side_encryption = "AES256"
  content_type           = endswith(each.key, ".yaml") ? "application/yaml" : "text/plain"
}

module "compute" {
  source = "../../modules/compute"

  name_prefix           = local.name_prefix
  project_tag           = var.project_name
  environment           = var.environment
  aws_region            = var.aws_region
  instance_type         = var.instance_type
  ami_id                = var.ami_id
  subnet_id             = module.networking.public_subnet_id
  security_group_id     = module.networking.security_group_id
  instance_profile_name = module.identity.instance_profile_name
  bucket_name           = module.storage.bucket_name
  deploy_prefix         = local.deploy_prefix
  domain                = var.domain
  use_sslip_domain      = var.use_sslip_domain
  ssm_parameter_prefix  = var.ssm_parameter_prefix
  web_log_group_name    = local.web_log_group_name
  proxy_log_group_name  = local.proxy_log_group_name
  host_log_group_name   = local.host_log_group_name
  metric_namespace      = local.metric_namespace

  depends_on = [aws_s3_object.deploy_assets]
}

module "monitoring" {
  source = "../../modules/monitoring"

  project_name         = var.project_name
  environment          = var.environment
  aws_region           = var.aws_region
  instance_id          = module.compute.instance_id
  web_log_group_name   = local.web_log_group_name
  proxy_log_group_name = local.proxy_log_group_name
  host_log_group_name  = local.host_log_group_name
  metric_namespace     = local.metric_namespace
  alarm_actions        = var.alarm_actions
}
