locals {
  effective_domain = var.use_sslip_domain ? "${replace(aws_eip.app.public_ip, ".", "-")}.sslip.io" : coalesce(var.domain, "invalid.invalid")
}

data "aws_ami" "ubuntu" {
  count = var.ami_id == null ? 1 : 0

  most_recent = true
  owners      = ["099720109477"]

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }

  filter {
    name   = "architecture"
    values = ["x86_64"]
  }

  filter {
    name   = "root-device-type"
    values = ["ebs"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

resource "aws_instance" "app" {
  ami                    = var.ami_id != null ? var.ami_id : data.aws_ami.ubuntu[0].id
  instance_type          = var.instance_type
  subnet_id              = var.subnet_id
  vpc_security_group_ids = [var.security_group_id]
  iam_instance_profile   = var.instance_profile_name

  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = 30
    encrypted             = true
    delete_on_termination = true
  }

  user_data = templatefile("${path.module}/templates/user_data.sh.tftpl", {
    aws_region           = var.aws_region
    deploy_bucket        = var.bucket_name
    deploy_prefix        = var.deploy_prefix
    project_name         = var.project_tag
    environment          = var.environment
    domain               = local.effective_domain
    ssm_parameter_prefix = var.ssm_parameter_prefix
    web_log_group_name   = var.web_log_group_name
    proxy_log_group_name = var.proxy_log_group_name
    host_log_group_name  = var.host_log_group_name
    metric_namespace     = var.metric_namespace
    app_dir              = "/opt/admosa"
  })

  tags = {
    Name        = "${var.name_prefix}-app"
    Project     = var.project_tag
    Environment = var.environment
  }

  lifecycle {
    precondition {
      condition     = var.use_sslip_domain || try(trimspace(var.domain) != "", false)
      error_message = "Set domain to a public hostname or enable use_sslip_domain."
    }

    prevent_destroy = true
  }
}

resource "aws_eip" "app" {
  domain = "vpc"

  tags = {
    Name = "${var.name_prefix}-app"
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_eip_association" "app" {
  instance_id   = aws_instance.app.id
  allocation_id = aws_eip.app.id
}
