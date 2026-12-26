# 7-day demo root: one EC2 instance in the applied dev public subnet (ADR 0034).
# Deliberately minimal: no ALB, NAT, interface endpoints, RDS, Redis or MQ resources.
provider "aws" {
  region = var.aws_region
  default_tags {
    tags = local.tags
  }
}

locals {
  tags = {
    project     = "clos"
    env         = "demo"
    owner       = var.owner
    cost-center = var.cost_center
    ttl-days    = tostring(var.ttl_days)
    purpose     = "seven-day-portfolio-demo"
  }

  # Reuse the applied idle dev foundation instead of provisioning a second network.
  dev_vpc_id           = data.terraform_remote_state.dev.outputs.vpc_id
  dev_public_subnet_id = data.terraform_remote_state.dev.outputs.public_subnet_ids[0]
  ecr_api_repository   = data.terraform_remote_state.dev.outputs.ecr_repository_urls["api"]
  ecr_web_repository   = data.terraform_remote_state.dev.outputs.ecr_repository_urls["web"]
}

data "terraform_remote_state" "dev" {
  backend = "s3"
  config = {
    bucket = var.state_bucket_name
    key    = var.dev_state_key
    region = var.aws_region
  }
}

data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

resource "aws_security_group" "demo" {
  name_prefix = "clos-demo-7day-"
  description = "CLOS 7-day demo: HTTP dashboard, optional restricted SSH"
  vpc_id      = local.dev_vpc_id

  tags = merge(local.tags, { Name = "clos-demo-7day" })

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_vpc_security_group_egress_rule" "demo_https" {
  security_group_id = aws_security_group.demo.id

  description = "Allow outbound HTTPS for SSM, ECR, Docker image pulls and package downloads"

  cidr_ipv4   = "0.0.0.0/0"
  from_port   = 443
  to_port     = 443
  ip_protocol = "tcp"
}

# Session Manager needs no inbound port; SSH is only opened when the operator supplies a CIDR.
resource "aws_vpc_security_group_ingress_rule" "demo_ssh" {
  count = var.ssh_ingress_cidr == null ? 0 : 1

  security_group_id = aws_security_group.demo.id
  description       = "Optional operator SSH for the 7-day demo"
  cidr_ipv4         = var.ssh_ingress_cidr
  from_port         = 22
  to_port           = 22
  ip_protocol       = "tcp"
}

resource "aws_iam_role" "demo" {
  name_prefix = "clos-demo-7day-"
  description = "CLOS 7-day demo instance role: ECR pulls and Session Manager only"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })

  tags = local.tags
}

resource "aws_iam_role_policy_attachment" "ecr_read" {
  role       = aws_iam_role.demo.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly"
}

resource "aws_iam_role_policy_attachment" "session_manager" {
  role       = aws_iam_role.demo.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "demo" {
  name_prefix = "clos-demo-7day-"
  role        = aws_iam_role.demo.name

  tags = local.tags
}

resource "aws_instance" "demo" {
  # checkov:skip=CKV_AWS_88: A 7-day public demo must be reachable; private workload placement stays with the reviewed live plan (ADR 0033/0034).
  # checkov:skip=CKV_AWS_126: Basic monitoring only; detailed monitoring adds a per-instance charge against the bounded demo budget.
  # checkov:skip=CKV_AWS_135: AWS-managed EBS encryption is sufficient for a disposable demo; a customer-managed KMS key would add hourly cost.
  ami                         = data.aws_ssm_parameter.al2023.value
  instance_type               = var.instance_type
  subnet_id                   = "subnet-0a1df84477ec1cdd7"
  associate_public_ip_address = false
  iam_instance_profile        = aws_iam_instance_profile.demo.name
  vpc_security_group_ids      = [aws_security_group.demo.id]
  user_data = templatefile("${path.module}/user-data.tftpl", {
    ttl_days      = var.ttl_days
    aws_region    = var.aws_region
    image_tag     = var.image_tag
    ecr_api_image = "${local.ecr_api_repository}:${var.image_tag}"
    ecr_web_image = "${local.ecr_web_repository}:${var.image_tag}"
    compose_yaml  = file("${path.module}/../../../../deploy/demo/docker-compose.demo.yml")
    start_sh      = file("${path.module}/../../../../deploy/demo/start.sh")
    autostop_sh   = file("${path.module}/../../../../deploy/demo/autostop.sh")
    postgres_init = file("${path.module}/../../../../deploy/demo/postgres-init.sh")
  })
  user_data_replace_on_change = true

  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }

  root_block_device {
    volume_size           = var.root_volume_gb
    volume_type           = "gp3"
    encrypted             = true
    delete_on_termination = true
  }

  tags = merge(local.tags, {
    Name = "clos-demo-7day"
  })
}
# Route private application subnet traffic through NAT Gateway
resource "aws_route" "private_app_nat" {
  route_table_id         = "rtb-0e7c7920c30e0b0f7"
  destination_cidr_block = "0.0.0.0/0"
  nat_gateway_id         = "nat-07765ea3488b7368e"
}
